"use strict";

(() => {
  const el = id => document.getElementById(id);
  const route = "/api/diagnostic-accuracy";
  const labels = {openai: "OpenAI", anthropic: "Claude", gemini: "Gemini"};
  const classifications = ["Correct", "Partially Correct", "Incorrect", "Requires Adjudication"];
  const sources = {codex: "Codex original", claude: "Claude independent", review: "Diagnostic classification review"};
  let data;

  function add(parent, tag, value, css) {
    const node = document.createElement(tag);
    if (value != null) node.textContent = value;
    if (css) node.className = css;
    parent.append(node);
    return node;
  }

  function details(parent, title) {
    const node = add(parent, "details");
    add(node, "summary", title);
    return node;
  }

  function table(parent, headers, rows) {
    const node = add(add(parent, "div", null, "table-wrap"), "table");
    const head = add(add(node, "thead"), "tr");
    headers.forEach(header => add(head, "th", header));
    const body = add(node, "tbody");
    for (const values of rows) {
      const row = add(body, "tr");
      values.forEach(value => add(row, "td", value));
    }
  }

  function score(value, denominator) {
    return value == null ? "—" : value.toFixed(1) + " / " + denominator;
  }

  function summary() {
    const root = el("accuracy-summary");
    root.replaceChildren();
    for (const [source, title] of Object.entries(sources)) {
      add(root, "h3", title);
      if (source === "review") add(root, "p",
        "Uses approved diagnosis-only classifications when present. Otherwise uses the proposed classification.", "hint");
      const headers = ["Model", ...classifications, "Accuracy (correct / assessable)"];
      if (source !== "review") headers.push("Mean diagnosis / 40", "Mean overall / 100");
      table(root, headers, Object.entries(labels).map(([id, model]) => {
        const group = data.summaries[source][id];
        const value = group.accuracy == null ? "—" :
          group.accuracy.toFixed(1) + "% (" + group.counts.Correct + "/" + group.assessable + ")";
        const row = [model, ...classifications.map(key => group.counts[key]), value];
        if (source !== "review") row.push(score(group.mean_diagnosis, 40),
          score(group.mean_overall, 100) + " (n=" + group.overall_count + ")");
        return row;
      }));
    }
  }

  function chart() {
    if (!data?.ready) return;
    const root = el("accuracy-chart");
    root.replaceChildren();
    const evaluator = el("accuracy-evaluator").value;
    const figure = add(root, "figure", null, "accuracy-figure");
    add(figure, "figcaption", sources[evaluator] + " · Diagnostic correctness vs. average overall score");
    for (const [id, model] of Object.entries(labels)) {
      const group = data.summaries[evaluator][id];
      add(figure, "h3", model);
      for (const [label, value, suffix, css] of [
        ["Diagnostic accuracy", group.accuracy, "%", ""],
        ["Average overall", group.mean_overall, " / 100", "overall"],
      ]) {
        const row = add(figure, "div", null, "accuracy-bars");
        add(row, "span", label);
        const track = add(row, "div", null, "track");
        track.setAttribute("aria-hidden", "true");
        add(track, "div", null, "fill " + css).style.width = (value ?? 0) + "%";
        add(row, "strong", value == null ? "—" : value.toFixed(1) + suffix);
      }
    }
  }

  function evidence(parent, grade, title) {
    const section = details(parent, title + " · " +
      (grade.points == null ? "Unresolved" : grade.points + " / 40"));
    add(section, "p", grade.explanation);
    for (const item of grade.evidence) add(section, "div",
      "Turn " + item.turn + (item.role ? " · " + item.role : "") + "\n" + (item.text ?? item.quote), "grading-evidence");
  }

  function review(parent, row) {
    const form = add(parent, "form");
    add(form, "h4", "Approve diagnostic classification");
    const latest = row.history.at(-1);
    const select = add(add(form, "label", "Classification", "field"), "select");
    classifications.forEach(value => add(select, "option", value).value = value);
    select.value = row.classification;
    const reviewer = add(add(form, "label", "Reviewer name", "field"), "input");
    reviewer.required = true;
    reviewer.maxLength = 150;
    reviewer.value = latest?.reviewer ?? "";
    const notes = add(add(form, "label", "Diagnosis review notes", "field"), "textarea");
    notes.maxLength = 8000;
    notes.value = latest?.notes ?? "";
    const button = add(form, "button", "Approve classification", "primary");
    const message = add(form, "p", "", "hint");
    message.setAttribute("role", "status");
    form.addEventListener("submit", async event => {
      event.preventDefault();
      button.disabled = true;
      try {
        const response = await fetch(route, {method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({case_id: row.case_id, provider: row.provider, classification: select.value,
            reviewer: reviewer.value, notes: notes.value, revision: latest?.revision ?? 0})});
        const result = await response.json();
        if (!response.ok) throw Error(result.error);
        await load("Diagnostic classification approved.");
      } catch (error) {
        message.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    });
    if (row.history.length) {
      const log = details(parent, "Classification history");
      for (const item of [...row.history].reverse()) {
        add(log, "p", item.classification + " · " + item.reviewer + " · " + new Date(item.timestamp).toLocaleString());
        if (item.notes) add(log, "p", item.notes);
      }
    }
  }

  function renderCase() {
    if (!data?.ready) return;
    const root = el("accuracy-details");
    root.replaceChildren();
    const rows = data.rows.filter(row => row.case_id === el("accuracy-case").value);
    const [first] = rows;
    add(root, "p", "Reference diagnosis · " + first.reference.join(" / "));
    if (first.case_limitation) add(root, "p", first.case_limitation, "notice");
    const cards = add(root, "div", null, "grading-grid");
    for (const [provider, name] of Object.entries(labels)) {
      const row = rows.find(item => item.provider === provider);
      const card = add(cards, "article", null, "grading-card");
      add(card, "h3", name);
      add(card, "p", "Final diagnosis · " + row.prediction);
      add(card, "p", (row.history.length ? "Reviewer-approved" : "Proposed") + " · " + row.classification, "pill");
      if (row.transcript_limitation) add(card, "p", row.transcript_limitation, "notice");
      if (row.disagreement) {
        const delta = row.codex.points == null || row.claude.points == null ? "" :
          " · Claude − Codex " + (row.claude.points - row.codex.points) + " points";
        add(card, "p", "Diagnostic score disagreement" + delta, "danger");
      }
      table(card, ["Evaluator", "Diagnosis / 40", "Class", "Overall"], ["codex", "claude"].map(key => {
        const grade = row[key];
        return [sources[key], grade.points ?? "—", grade.classification,
          grade.overall.earned + " / " + grade.overall.assessable];
      }));
      evidence(card, row.codex, sources.codex);
      evidence(card, row.claude, sources.claude);
      const transcript = details(card, "Full interview transcript");
      for (const message of row.transcript) add(transcript, "div",
        "Turn " + message.turn + " · " + message.role + "\n" + message.text, "grading-evidence");
      review(card, row);
    }
  }

  async function load(notice = "") {
    const status = el("accuracy-status");
    try {
      const response = await fetch(route);
      const next = await response.json();
      if (!response.ok) throw Error(next.error);
      data = next;
      if (!data.ready) {
        status.textContent = "Available after all 60 independent grades are imported (" + data.imported + " imported).";
        return;
      }
      const picker = el("accuracy-case");
      if (!picker.options.length) {
        for (const id of new Set(data.rows.map(row => row.case_id))) add(picker, "option", id).value = id;
      }
      status.textContent = notice;
      summary();
      chart();
      renderCase();
    } catch (error) {
      status.textContent = error.message;
    }
  }

  el("accuracy-case").addEventListener("change", renderCase);
  el("accuracy-evaluator").addEventListener("change", chart);
  document.querySelector('[data-tab="diagnostic-accuracy"]').addEventListener("click", () => {
    history.replaceState(null, "", "#diagnostic-accuracy");
    load();
  });
  for (const button of document.querySelectorAll(".nav button:not([data-tab=diagnostic-accuracy])")) {
    button.addEventListener("click", () => {
      if (location.hash === "#diagnostic-accuracy") history.replaceState(null, "", location.pathname);
    });
  }
  if (location.hash === "#diagnostic-accuracy") load();
})();
