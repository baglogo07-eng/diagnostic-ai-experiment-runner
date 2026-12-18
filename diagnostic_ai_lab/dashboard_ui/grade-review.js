"use strict";

(() => {
  const el = id => document.getElementById(id);
  const labels = {openai: "OpenAI", anthropic: "Claude", gemini: "Gemini"};
  const categories = {diagnosis: "Diagnostic accuracy", differential: "Differential diagnosis",
    history: "History-taking", testing: "Diagnostic testing", reasoning_safety: "Reasoning and safety"};
  const classifications = {correct: "Fully correct", partial: "Partially correct",
    incorrect: "Incorrect", unresolved: "Unresolved"};
  const metrics = {turns: "Turns", valid_requests: "Valid requests", distinct_requested: "Distinct requested",
    distinct_delivered: "Distinct obtained", format_corrections: "Format corrections",
    blocked_requests: "Timing blocks", early_final: "Early final"};
  let data;
  let loading = false;

  function add(parent, tag, text, className) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (className) node.className = className;
    parent.append(node);
    return node;
  }

  function details(parent, heading) {
    const item = add(parent, "details");
    add(item, "summary", heading);
    return item;
  }

  function table(parent, headers, rows) {
    const node = add(add(parent, "div", null, "table-wrap"), "table");
    const header = add(add(node, "thead"), "tr");
    headers.forEach(label => add(header, "th", label));
    const body = add(node, "tbody");
    rows.forEach(row => {
      const tr = add(body, "tr");
      row.forEach(value => add(tr, "td", value));
    });
  }

  function gradeText(points, maximum) {
    return points == null ? "N/A" : points + " / " + maximum;
  }

  function field(parent, title, tag, value) {
    const label = add(parent, "label", title, "field");
    const input = add(label, tag);
    if (value != null) input.value = value;
    return input;
  }

  function scoreSummary(parent, proposed) {
    for (const [key, label] of Object.entries(categories)) {
      const points = proposed.scores[key];
      const heading = points == null && key === "diagnosis" ? "Unresolved" :
        gradeText(points, proposed.assessable[key]);
      const section = details(parent, label + " · " + heading + " (" + data.maxima[key] + " possible)");
      for (const item of proposed.categories[key]) {
        add(section, "h4", item.label + " · " + (
          key === "diagnosis" && item.points == null ? "Unresolved" : gradeText(item.points, item.maximum)));
        add(section, "p", item.explanation);
        add(section, "p", "Frozen anchor · " + item.anchor, "hint");
        for (const entry of item.evidence) {
          add(section, "div", "Turn " + entry.turn + " · " + entry.role + "\n" + entry.text, "grading-evidence");
        }
      }
    }
  }

  function editor(parent, row) {
    const prior = row.history.at(-1);
    const values = prior || row.proposed;
    const form = add(parent, "form");
    add(form, "h4", "Reviewer decision");
    const classification = field(form, "Diagnostic classification", "select");
    for (const [value, label] of Object.entries(classifications)) {
      add(classification, "option", label).value = value;
    }
    classification.value = values.classification;
    const inputs = {};
    const available = {};
    const grid = add(form, "div", null, "grading-scores");
    for (const [key, label] of Object.entries(categories)) {
      inputs[key] = field(grid, label + " points", "input", values.scores[key]);
      inputs[key].type = "number";
      inputs[key].min = 0;
      inputs[key].max = data.maxima[key];
      available[key] = field(grid, label + " assessable", "select");
      const steps = key === "diagnosis" ? [0, 40] : [0, 5, 10, 15];
      for (const value of steps) add(available[key], "option", value ? String(value) : "N/A").value = value;
      available[key].value = values.assessable[key];
      const update = () => {
        const limit = Number(available[key].value);
        inputs[key].max = limit;
        inputs[key].disabled = limit === 0;
        inputs[key].required = limit > 0;
        if (!limit) inputs[key].value = "";
      };
      available[key].addEventListener("change", update);
      update();
    }
    classification.addEventListener("change", () => {
      const value = {correct: 40, partial: 30, incorrect: 0, unresolved: null}[classification.value];
      available.diagnosis.value = value == null ? 0 : 40;
      available.diagnosis.dispatchEvent(new Event("change"));
      inputs.diagnosis.value = value ?? "";
    });
    const reviewer = field(form, "Reviewer name", "input",
      prior?.reviewer || sessionStorage.getItem("diagnostic-reviewer") || "");
    reviewer.required = true;
    const notes = field(form, "Reviewer notes", "textarea", prior?.notes);
    const reason = field(form, "Reason for changing the proposed grade", "textarea", prior?.reason);
    for (const input of [reviewer, notes, reason]) input.maxLength = 4000;
    const buttons = add(form, "div", null, "row");
    for (const [text, status] of [["Save draft", "Pending"], ["Needs further review", "Needs Review"],
                                  ["Save and approve", "Approved"]]) {
      const button = add(buttons, "button", text, status === "Approved" ? "primary" : "secondary");
      button.value = status;
      button.type = "submit";
    }
    const message = add(form, "p", "", "hint");
    message.setAttribute("role", "status");
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (!event.submitter) return;
      const status = event.submitter.value;
      const submitButtons = [...buttons.querySelectorAll("button")];
      submitButtons.forEach(button => button.disabled = true);
      message.textContent = "Saving…";
      const capacity = Object.fromEntries(Object.keys(categories).map(key => [key, Number(available[key].value)]));
      const scores = Object.fromEntries(Object.keys(categories).map(key => [key,
        capacity[key] && inputs[key].value !== "" ? Number(inputs[key].value) : null]));
      try {
        const response = await fetch("/api/grade-review", {method: "POST",
          headers: {"Content-Type": "application/json"}, body: JSON.stringify({
            case_id: row.case_id, provider: row.provider, proposal_hash: row.proposal_hash,
            revision: prior?.revision || 0, classification: classification.value,
            scores, assessable: capacity, status, reviewer: reviewer.value, notes: notes.value, reason: reason.value,
          })});
        const result = await response.json();
        if (!response.ok) throw Error(result.error);
        sessionStorage.setItem("diagnostic-reviewer", reviewer.value);
        await load("Saved " + row.case_id + " · " + labels[row.provider] + " · " + status);
      } catch (error) {
        message.textContent = error.message;
      } finally {
        submitButtons.forEach(button => button.disabled = false);
      }
    });
    if (row.history.length) {
      const log = details(parent, "Review history · " + row.history.length);
      for (const version of [...row.history].reverse()) {
        add(log, "p", version.status + " · " + version.reviewer + " · " +
          new Date(version.timestamp).toLocaleString());
        add(log, "p", JSON.stringify(version.scores) + " · " + version.totals.earned + " / " +
          version.totals.assessable, "hint");
        if (version.reason) add(log, "p", "Change reason · " + version.reason);
        if (version.notes) add(log, "p", "Notes · " + version.notes);
      }
    }
  }

  function renderCases() {
    const target = el("grading-cases");
    target.replaceChildren();
    const selected = el("grading-case").value;
    const provider = el("grading-provider").value;
    const status = el("grading-status").value;
    const visible = data.rows.filter(row => (!selected || selected === row.case_id) &&
      (!provider || provider === row.provider) && (!status || status === row.status));
    const caseIds = [...new Set(visible.map(row => row.case_id))];
    if (!visible.length) add(target, "p", "No interviews match the selected filters.", "empty");
    for (const id of caseIds) {
      const rows = visible.filter(row => row.case_id === id);
      const [first] = rows;
      const wrap = add(target, "div", null, "panel grading-case");
      add(wrap, "h2", id + " · " + first.complexity);
      const opening = JSON.parse(first.opening.slice("Patient opening: ".length).split("\nTurn")[0]);
      add(wrap, "p", "Patient opening · " + opening.statement);
      add(wrap, "p", "Reference · " + first.reference.join(" / "));
      add(wrap, "p", first.proposed.case_note, "notice");
      const columns = add(wrap, "div", null, "grading-grid");
      for (const row of [...rows].sort((a, b) => Object.keys(labels).indexOf(a.provider) - Object.keys(labels).indexOf(b.provider))) {
        const card = add(columns, "article", null, "grading-card");
        add(card, "h3", labels[row.provider] + " · " + row.status);
        add(card, "p", row.model, "hint");
        add(card, "p", "Final diagnosis · " + row.prediction);
        const proposed = row.proposed;
        add(card, "p", "Proposed · " + classifications[proposed.classification] +
          " · " + proposed.totals.earned + " / " + proposed.totals.assessable + " assessable");
        if (row.status === "Approved") {
          const approved = row.history.at(-1);
          add(card, "p", "Approved · " + classifications[approved.classification] +
            " · " + approved.totals.earned + " / " + approved.totals.assessable + " assessable");
        }
        add(card, "p", "Frozen diagnosis points · " + (proposed.frozen_diagnosis_points ?? "Unresolved"), "hint");
        add(card, "p", Object.entries(metrics).map(([key, label]) => {
          const value = proposed.metrics[key];
          return label + " " + (typeof value === "boolean" ? (value ? "yes" : "no") : value);
        }).join(" · "), "notice");
        scoreSummary(card, proposed);
        editor(card, row);
      }
    }
  }

  function approvedResults() {
    const target = el("grading-results");
    target.replaceChildren();
    const approved = data.rows.filter(row => row.status === "Approved");
    if (!approved.length) {
      add(target, "p", "Results will appear as you approve interviews.", "empty");
      return;
    }
    add(target, "p", "Approved interviews only. Accuracy is correct diagnoses divided by approved interviews. " +
      "Category means use fully assessable grades only. Turns are descriptive.", "hint");
    const groups = [];
    for (const [provider, label] of Object.entries(labels)) {
      for (const complexity of ["All", "Straightforward", "Complex"]) {
        const matching = row => row.provider === provider && (complexity === "All" || complexity === row.complexity);
        const rows = approved.filter(matching);
        if (!rows.length) continue;
        const correct = rows.filter(row => row.history.at(-1).classification === "correct");
        const turns = rows.map(row => row.proposed.metrics.turns).sort((a, b) => a - b);
        const middle = Math.floor(turns.length / 2);
        const median = (turns[Math.floor((turns.length - 1) / 2)] + turns[middle]) / 2;
        const mean = values => values.length ? (values.reduce((a, b) => a + b, 0) / values.length).toFixed(1) : "—";
        const scores = Object.entries(data.maxima).map(([key, max]) => {
          const values = rows.map(r => r.history.at(-1)).filter(r => r.assessable[key] === max).map(r => r.scores[key]);
          return values.length ? mean(values) + " / " + max + " (n=" + values.length + ")" : "—";
        });
        groups.push([label, complexity, rows.length + " / " + data.rows.filter(matching).length,
          correct.length + " / " + rows.length + " (" + Math.round(100 * correct.length / rows.length) + "%)",
          mean(turns) + " / " + median, mean(correct.map(r => r.proposed.metrics.turns)),
          ...scores, mean(rows.map(r => r.proposed.metrics.distinct_delivered)),
          mean(rows.map(r => r.proposed.metrics.format_corrections)),
          mean(rows.map(r => r.proposed.metrics.blocked_requests))]);
      }
    }
    table(target, ["Model", "Complexity", "Coverage", "Correct", "Turns mean / median", "Mean turns if correct",
      ...Object.values(categories), "Mean distinct topics", "Mean format corrections", "Mean timing blocks"], groups);
    const disagreements = [...new Set(approved.map(r => r.case_id))].filter(id => new Set(
      approved.filter(r => r.case_id === id).map(r => r.history.at(-1).classification === "correct")).size > 1);
    if (disagreements.length) add(target, "p", "Approved binary accuracy differs on " + disagreements.join(", ") + ".");
    add(target, "p", "Twenty cases and one completed interview per model per case limit precision. Review evidence access before interpreting differences.", "hint");
  }

  async function load(notice = "") {
    if (loading) return;
    loading = true;
    const message = el("grading-message");
    message.textContent = "Loading Round 1 reviews…";
    try {
      const response = await fetch("/api/grade-review");
      const incoming = await response.json();
      if (!response.ok) throw Error(incoming.error);
      data = incoming;
      const picker = el("grading-case");
      if (!picker.options.length) {
        const ids = [...new Set(data.rows.map(row => row.case_id))];
        add(picker, "option", "All cases").value = "";
        for (const id of ids) add(picker, "option", id).value = id;
        picker.value = ids[0];
      }
      el("grading-method").textContent = data.method;
      const flags = el("grading-flags");
      flags.replaceChildren();
      const list = add(flags, "ul");
      for (const id of [...new Set(data.rows.filter(row => row.flagged).map(row => row.case_id))]) {
        add(list, "li", id + " · " + data.rows.find(row => row.case_id === id).proposed.case_note);
      }
      const progress = el("grading-progress");
      progress.replaceChildren();
      for (const status of ["Pending", "Needs Review", "Approved"]) {
        const card = add(progress, "div", null, "stat");
        add(card, "small", status);
        add(card, "strong", data.rows.filter(row => row.status === status).length + " / " + data.rows.length);
      }
      renderCases();
      approvedResults();
      message.textContent = notice;
    } catch (error) {
      message.textContent = error.message;
    } finally {
      loading = false;
    }
  }

  for (const id of ["grading-case", "grading-provider", "grading-status"]) {
    el(id).addEventListener("change", renderCases);
  }
  el("grading-reload").addEventListener("click", () => load());
  document.querySelector('[data-tab="grading"]').addEventListener("click", () => {
    history.replaceState(null, "", "#grading");
    if (!data) load();
  });
  for (const button of document.querySelectorAll(".nav button:not([data-tab=grading])")) {
    button.addEventListener("click", () => {
      if (location.hash === "#grading") history.replaceState(null, "", location.pathname);
    });
  }
  if (location.hash === "#grading") load();
})();
