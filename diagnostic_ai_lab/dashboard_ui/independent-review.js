"use strict";

(() => {
  const el = id => document.getElementById(id);
  const route = "/api/independent-review";
  const labels = {openai: "OpenAI", anthropic: "Claude", gemini: "Gemini"};
  const methods = {original: "Original provisional", claude: "Claude independent",
    human: "Original human-approved", independent_approved: "Independent human-approved"};
  const names = {diagnosis: "Diagnostic accuracy", differential: "Differential diagnosis", history: "History-taking",
    testing: "Diagnostic testing", reasoning_safety: "Clinical reasoning and safety"};
  let currentLoad = 0;

  function add(parent, tag, text, className) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (className) node.className = className;
    parent.append(node);
    return node;
  }

  function details(parent, title) {
    const node = add(parent, "details");
    add(node, "summary", title);
    return node;
  }

  function field(parent, title, tag, value = "") {
    const node = add(add(parent, "label", title, "field"), tag);
    node.value = value;
    return node;
  }

  function table(parent, headers, rows) {
    const grid = add(add(parent, "div", null, "table-wrap"), "table");
    const head = add(add(grid, "thead"), "tr");
    headers.forEach(title => add(head, "th", title));
    const body = add(grid, "tbody");
    for (const row of rows) {
      const tr = add(body, "tr");
      row.forEach(value => add(tr, "td", value));
    }
  }

  async function request(path, body) {
    const options = body == null ? {} : {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(body)};
    const response = await fetch(route + path, options);
    const result = await response.json();
    if (!response.ok) throw Error(result.error || "Review request failed.");
    return result;
  }

  function transcript(card, response) {
    const node = details(card, "Original interview transcript");
    const labelsByRole = {instructions: "Interview instructions", simulator: "Simulator", response: "Model response"};
    for (const message of response.transcript) {
      add(node, "div", (message.turn ? "Turn " + message.turn + " · " : "") +
        labelsByRole[message.role] + "\n" + message.text, "grading-evidence");
    }
  }

  function rubricPanel(parent, rubric, grade, edit) {
    const entries = {};
    for (const [category, criteria] of Object.entries(rubric.criteria)) {
      const scores = Object.keys(criteria).map(id => grade.criteria[id].score);
      const earned = scores.reduce((sum, value) => sum + (value ?? 0), 0);
      const available = Object.values(criteria).reduce((sum, item, index) => sum +
        (scores[index] == null ? 0 : item[1]), 0);
      const group = details(parent, names[category] + " · " + (available ? earned + " / " + available : "N/A"));
      for (const [key, [label, max]] of Object.entries(criteria)) {
        const item = grade.criteria[key];
        add(group, "h4", label + " · " + (item.score == null ? "N/A" : item.score + " / " + max));
        if (!edit) {
          add(group, "p", item.explanation);
          for (const excerpt of item.excerpts) add(group, "div",
            "Turn " + excerpt.turn + "\n" + excerpt.quote, "grading-evidence");
          continue;
        }
        const score = field(group, "Points (blank for N/A)", "input", item.score ?? "");
        score.type = "number";
        score.min = 0;
        score.max = max;
        const explanation = field(group, "Explanation", "textarea", item.explanation);
        const evidence = field(group, "Transcript excerpts (JSON list of turn and quote)", "textarea",
          JSON.stringify(item.excerpts, null, 2));
        entries[key] = {score, max, explanation, evidence};
      }
    }
    return entries;
  }

  function gradingPanel(card, caseId, response, rubric, revisions) {
    const source = [...revisions].reverse().find(event => event.kind === "claude");
    add(card, "h4", "Claude grading");
    if (!source) {
      add(card, "p", "Awaiting Claude JSON import.", "hint");
      return;
    }
    const latest = revisions.at(-1);
    const original = source.grade;
    add(card, "p", original.evaluator + " · " + original.total + " / " + original.assessable + " assessable");
    if (original.flags.length) add(card, "p", original.flags.join(" · "), "notice");
    rubricPanel(details(card, "Claude’s original grades and explanations"), rubric, original, false);
    if (latest.kind === "approved") {
      const approved = details(card, "Approved independent grade · " + latest.grade.total +
        " / " + latest.grade.assessable);
      add(approved, "p", latest.reviewer + " · " + latest.notes);
      rubricPanel(approved, rubric, latest.grade, false);
    } else {
      const form = add(details(card, "Edit or approve independent grade"), "form", null, "blind-edit");
      const draft = latest.grade;
      const inputs = rubricPanel(form, rubric, draft, true);
      const flags = field(form, "Ambiguity flags (one per line)", "textarea", draft.flags.join("\n"));
      const reviewer = field(form, "Reviewer name", "input", latest.reviewer || "");
      reviewer.required = true;
      const notes = field(form, "Review notes or reason for changes", "textarea", latest.notes || "");
      const row = add(form, "div", null, "row");
      for (const [status, title] of [["draft", "Save draft"], ["needs_review", "Needs review"], ["approved", "Approve grade"]]) {
        const button = add(row, "button", title, status === "approved" ? "primary" : "secondary");
        button.type = "submit";
        button.value = status;
      }
      const feedback = add(form, "p", "", "hint");
      feedback.setAttribute("role", "status");
      form.addEventListener("submit", async event => {
        event.preventDefault();
        if (!event.submitter) return;
        const buttons = [...row.querySelectorAll("button")];
        buttons.forEach(button => button.disabled = true);
        try {
          let total = 0;
          let assessable = 0;
          const criteria = {};
          for (const [key, input] of Object.entries(inputs)) {
            const score = input.score.value === "" ? null : Number(input.score.value);
            criteria[key] = {score, explanation: input.explanation.value, excerpts: JSON.parse(input.evidence.value)};
            if (score != null) {
              total += score;
              assessable += input.max;
            }
          }
          await request("/decision", {case_id: caseId, response_id: response.response_id,
            input_hash: response.input_hash, revision: latest.revision, status: event.submitter.value,
            criteria, total, assessable, flags: flags.value.split("\n").filter(line => line.trim()),
            reviewer: reviewer.value, notes: notes.value});
          await load("Saved independent review.");
        } catch (error) {
          feedback.textContent = error.message;
        } finally {
          buttons.forEach(button => button.disabled = false);
        }
      });
    }
    const log = details(card, "Revision history · " + revisions.length);
    for (const revision of [...revisions].reverse()) {
      const entry = details(log, revision.kind + " · " + new Date(revision.timestamp).toLocaleString());
      add(entry, "p", revision.reviewer || revision.grade.evaluator);
      if (revision.notes) add(entry, "p", revision.notes);
      add(entry, "p", revision.grade.total + " / " + revision.grade.assessable + " assessable");
      if (revision.grade.flags.length) add(entry, "p", revision.grade.flags.join(" · "), "hint");
      rubricPanel(entry, rubric, revision.grade, false);
    }
  }

  function renderCase(data) {
    const panel = el("blind-content");
    panel.replaceChildren();
    const [savedCase] = data.packet.cases;
    const wrap = add(panel, "div", null, "panel grading-case");
    add(wrap, "h2", savedCase.case_id + " · " + (savedCase.complexity === "more" ? "Complex" : "Straightforward"));
    add(wrap, "p", savedCase.simulator_reference.opening);
    add(wrap, "p", "Reference · " + savedCase.reference_diagnoses.exact.join(" / "));
    const anchor = details(wrap, "Frozen grading anchors and simulator reference");
    add(anchor, "pre", JSON.stringify({diagnosis: savedCase.reference_diagnoses, review: savedCase.review_anchors,
      history: savedCase.history_anchors, topics: savedCase.simulator_reference.topics}, null, 2), "blind-history");
    const cards = add(wrap, "div", null, "grading-grid");
    for (const response of savedCase.responses) {
      const card = add(cards, "article", null, "grading-card");
      add(card, "h3", "Response " + response.response_id);
      transcript(card, response);
      const review = data.history.find(row => row.response_id === response.response_id);
      gradingPanel(card, savedCase.case_id, response, data.packet.rubric, review?.revisions || []);
    }
  }

  function renderComparison(data) {
    const panel = el("blind-comparison");
    panel.replaceChildren();
    if (!data.complete) {
      add(panel, "p", "Provider mapping and comparison unlock after 60 Claude grades have been imported.");
      return;
    }
    const show = score => score ? score.earned + " / " + score.assessable : "—";
    add(panel, "p", "Rankings use only cases fully assessable for all three models under each method. " +
      "A row is flagged when the diagnosis points differ, full totals differ by at least 10 points, or Claude adds a flag.", "hint");
    table(panel, ["Method", "Matched cases", "Rankings and averages"], Object.entries(data.rankings).map(([key, r]) =>
      [methods[key], r.cases, r.ranks.map(model =>
        model.rank + ". " + labels[model.provider] + " " + model.mean.toFixed(1)).join(" · ") || "—"]));
    const selected = el("blind-case").value;
    add(panel, "h3", selected + " · Codex vs. Claude");
    for (const row of data.comparison.filter(entry => entry.case_id === selected)) {
      const review = data.history.find(entry => entry.response_id === row.response_id);
      const claude = [...review.revisions].reverse().find(event => event.kind === "claude").grade;
      const delta = row.differences.original;
      const summary = details(panel, [
        "Response " + row.response_id + " · " + labels[row.provider],
        "Codex " + show(row.scores.original),
        "Claude " + show(row.scores.claude),
        delta == null ? "Different assessable coverage or incomplete scores" :
          "Claude − Codex " + (delta > 0 ? "+" : "") + delta,
      ].join(" · "));
      if (row.flags.length) add(summary, "p", row.flags.join(" · "), "notice");
      const columns = add(summary, "div", null, "grid2");
      const codex = add(columns, "article", null, "grading-card");
      add(codex, "h4", "Codex provisional grade");
      for (const [key, items] of Object.entries(data.original_details[row.provider])) {
        const category = details(codex, names[key]);
        for (const item of items) {
          add(category, "h4", item.label + " · " +
            (item.points == null ? "N/A or unresolved" : item.points + " / " + item.maximum));
          add(category, "p", item.explanation);
          add(category, "p", "Frozen anchor · " + item.anchor, "hint");
          for (const excerpt of item.evidence) add(category, "div",
            "Turn " + excerpt.turn + " · " + excerpt.role + "\n" + excerpt.text, "grading-evidence");
        }
      }
      const independent = add(columns, "article", null, "grading-card");
      add(independent, "h4", "Claude independent grade");
      rubricPanel(independent, data.packet.rubric, claude, false);
    }
    const allCases = details(panel, "All 60 score comparisons");
    table(allCases, ["Case", "Response", "Model", ...Object.values(methods), "Claude − original",
      "Claude − original human", "Claude − independent human", "Review flags"],
      data.comparison.map(row => [row.case_id, row.response_id, labels[row.provider],
        ...Object.keys(methods).map(key => show(row.scores[key])),
        ...["original", "human", "independent_approved"].map(key => row.differences[key] ?? "—"),
        [row.disagreement ? "Review disagreement" : "", ...row.flags].filter(Boolean).join(" · ") || "—"]));
  }

  async function load(notice = "") {
    const loading = ++currentLoad;
    const status = el("blind-status");
    const picker = el("blind-case");
    if (!picker.options.length) {
      for (let n = 1; n <= 20; n++) {
        const id = "CASE_" + String(n).padStart(3, "0");
        add(picker, "option", id).value = id;
      }
    }
    status.textContent = "Loading independent review…";
    try {
      const data = await request("?case=" + encodeURIComponent(picker.value));
      if (loading !== currentLoad) return;
      el("blind-init").classList.toggle("hidden", data.initialized);
      el("blind-actions").classList.toggle("hidden", !data.initialized);
      if (!data.initialized) {
        status.textContent = "Initialize to assign a private A/B/C order for each case.";
        renderComparison(data);
        return;
      }
      status.textContent = (notice ? notice + " " : "") + data.imported + " / 60 Claude results imported · " +
        data.approved + " / 60 independently approved";
      renderCase(data);
      renderComparison(data);
    } catch (error) {
      if (loading === currentLoad) status.textContent = error.message;
    }
  }

  el("blind-init").addEventListener("click", async event => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await request("/init", {});
      await load();
    } catch (error) {
      el("blind-status").textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
  el("blind-compare").addEventListener("click", () => el("blind-comparison-heading").focus());
  el("blind-case").addEventListener("change", () => load());
  el("blind-import").addEventListener("click", () => el("blind-file").click());
  el("blind-file").addEventListener("change", async event => {
    const [file] = event.target.files;
    if (!file) return;
    try {
      const result = await request("/import", JSON.parse(await file.text()));
      await load("Imported " + result.imported + " new Claude results.");
    } catch (error) {
      el("blind-status").textContent = error.message;
    } finally {
      event.target.value = "";
    }
  });
  document.querySelector('[data-tab="independent"]').addEventListener("click", () => {
    history.replaceState(null, "", "#independent");
    load();
  });
  for (const button of document.querySelectorAll(".nav button:not([data-tab=independent])")) {
    button.addEventListener("click", () => {
      if (location.hash === "#independent") history.replaceState(null, "", location.pathname);
    });
  }
  if (location.hash === "#independent") load();
})();
