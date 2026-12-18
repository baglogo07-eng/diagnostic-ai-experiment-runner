"use strict";

(() => {
  const el = id => document.getElementById(id);
  const select = el("run-select");
  const labels = {openai: "OpenAI", anthropic: "Claude", gemini: "Gemini"};
  const integer = new Intl.NumberFormat();
  const costFormat = new Intl.NumberFormat("en-US", {
    style: "currency", currency: "USD", minimumFractionDigits: 6, maximumFractionDigits: 8,
  });
  let activeQuery = false;
  let previous = "";
  let selected = "";
  let choosing = 0;

  function append(parent, tag, text, cssClass = "") {
    const node = document.createElement(tag);
    node.textContent = text ?? "";
    if (cssClass) node.className = cssClass;
    parent.append(node);
    return node;
  }

  function formatToken(value) {
    return value == null ? "—" : integer.format(value);
  }

  function formatCost(value) {
    return value == null ? "—" : costFormat.format(Number(value));
  }

  function stats(rows) {
    const usage = rows.map(row => row.dashboard_usage);
    function sum(field) {
      const known = usage.filter(u => u[field] != null);
      return known.length ? known.reduce((total, u) => total + Number(u[field]), 0) : null;
    }
    return {
      input: sum("input_tokens"), output: sum("output_tokens"), cost: sum("estimated_usd"),
      partialUsage: usage.some(u => u.usage_incomplete || u.input_tokens == null),
      partialCost: usage.some(u => u.cost_incomplete || u.estimated_usd == null),
    };
  }

  function gradeLabel(grade) {
    if (!grade) return "Not graded";
    if (grade.status === "provisional") return grade.total == null
      ? "Provisional · diagnosis unresolved" : `${grade.total} / 100 · provisional`;
    if (grade.status === "graded") return `${grade.total} / 100`;
    return grade.status === "pending_review" ? "Pending review" : "Unassessable";
  }

  function comparisons(rows) {
    const container = el("runner-models");
    container.replaceChildren();
    if (!rows.length) {
      append(container, "div", "No completed interviews in this run.", "empty");
      return;
    }
    const groups = new Map();
    for (const row of rows) {
      const key = JSON.stringify([row.model.provider, row.model.model]);
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(row);
    }
    const wrapper = append(container, "div", "", "table-wrap");
    const table = append(wrapper, "table");
    const heading = append(append(table, "thead"), "tr");
    for (const name of ["Provider / model", "Interviews", "Final diagnoses", "Input / output tokens",
      "Estimated cost", "Reviewed / pending"]) append(heading, "th", name);
    const body = append(table, "tbody");
    for (const group of groups.values()) {
      const {provider, model} = group[0].model;
      const usage = stats(group);
      const reviewed = group.filter(row => row.grades?.some(g => g.status === "graded")).length;
      const pending = group.filter(row => !row.grades?.some(g => g.status === "graded") &&
        row.grades?.some(g => ["pending_review", "provisional"].includes(g.status))).length;
      const tr = append(body, "tr");
      for (const value of [
        (labels[provider] || provider) + " · " + model, group.length,
        new Set(group.filter(row => row.prediction).map(row => row.prediction.diagnosis)).size
          ? [...new Set(group.filter(row => row.prediction).map(row => row.prediction.diagnosis))].join("; ") : "—",
        `${formatToken(usage.input)} / ${formatToken(usage.output)}${usage.partialUsage && usage.input != null ? " (partial)" : ""}`,
        formatCost(usage.cost) + (usage.partialCost && usage.cost != null ? " (partial)" : ""),
        `${reviewed} / ${pending}`,
      ]) append(tr, "td", value);
    }
  }

  function interviews(rows) {
    const container = el("runner-interviews");
    const expanded = new Set([...container.querySelectorAll("details[open]")].map(d => d.dataset.key));
    container.replaceChildren();
    if (!rows.length) {
      append(container, "div", "Saved transcripts will appear here after an interview completes.", "empty");
      return;
    }
    for (const row of rows) {
      const {provider, model} = row.model;
      const usage = row.dashboard_usage;
      const details = append(container, "details", "", "runner-interview");
      details.dataset.key = JSON.stringify([row.experiment_id, row.case_id, provider]);
      details.open = expanded.has(details.dataset.key);
      const grade = row.grades?.findLast(g => g.status === "graded") || row.grades?.at(-1);
      const header = append(details, "summary", [
        row.case_id, labels[provider] || provider, row.prediction?.diagnosis || "No final diagnosis",
      ].join(" · "));
      append(header, "span", gradeLabel(grade), "pill");
      if (row.sync_receipts?.interview) append(header, "span", "Supabase copy verified", "pill");
      append(details, "p", [
        model, "Reported: " + (usage.reported_models.join(", ") || "unavailable"),
        `${row.turns} turns`, row.status === "turn_limit" ? "Turn limit reached" : "Final response",
      ].join(" · "), "muted small");
      append(details, "p", [
        `Input ${formatToken(usage.input_tokens)} · output ${formatToken(usage.output_tokens)} tokens`,
        `Estimated cost ${formatCost(usage.estimated_usd)}` + (usage.cost_incomplete && usage.estimated_usd != null ? " (partial)" : ""),
      ].join(" · "), "muted small");
      for (const [field, label] of Object.entries({
        reasoning: "Rationale", differential: "Differential", testing: "Testing", safety: "Safety",
      })) {
        if (row.prediction?.[field]) append(details, "p", label + " · " + row.prediction[field]);
      }
      if (grade) {
        append(details, "p", grade.version + " · " +
          Object.entries(grade.categories).map(([k, v]) => k.replaceAll("_", " ") + " " + (v ?? "needs adjudication")).join(" · "), "hint");
        if (grade.evaluator_model) append(details, "p",
          `Evaluator ${grade.evaluator_model} · minimum item confidence ${Math.round(100 * grade.confidence)}%`, "hint");
      }
      if (row.sync_receipts?.grade) append(details, "p",
        `${row.sync_receipts.grade} verified grade snapshot(s) in Supabase`, "hint");
      append(details, "h3", "Transcript");
      const list = append(details, "ol", "", "runner-transcript");
      for (const entry of row.transcript) {
        const item = append(list, "li");
        append(item, "strong", {system: "System instructions", user: "Patient / runner", assistant: "Model"}[entry.message.role] || entry.message.role);
        append(item, "pre", entry.message.content);
        if (entry.patient_response) {
          const {match, delivered} = entry.patient_response;
          append(item, "small", [match.canonical_topic, match.status.replaceAll("_", " "),
            delivered ? "" : "response not sent before turn limit"].filter(Boolean).join(" · "), "muted");
          if (!delivered) append(item, "pre", match.response);
        }
      }
    }
  }

  function render(rows) {
    const totals = stats(rows);
    const cards = el("runner-stats");
    cards.replaceChildren();
    for (const [label, value] of [["Saved interviews", rows.length], ["Input tokens", formatToken(totals.input)],
      ["Output tokens", formatToken(totals.output)], ["Estimated cost", formatCost(totals.cost)]]) {
      const card = append(cards, "div", "", "stat");
      append(card, "small", label);
      append(card, "strong", value);
    }
    comparisons(rows);
    interviews(rows);
  }

  async function refresh() {
    if (activeQuery) return;
    activeQuery = true;
    const generation = choosing;
    try {
      const query = selected ? "?" + new URLSearchParams({experiment: selected}) : "";
      const response = await fetch("/api/dashboard" + query, {cache: "no-store"});
      const data = await response.json();
      if (generation !== choosing) return;
      if (!response.ok) throw new Error(data.error || "Could not read the local results.");
      const snapshot = JSON.stringify(data);
      if (snapshot !== previous) {
        select.replaceChildren(...data.experiments.map(id => new Option(id, id)));
        select.value = data.selected || "";
        render(data.interviews);
        previous = snapshot;
      }
      el("runner-status").textContent = data.selected
        ? "Saved SQLite results · refreshes every 3 seconds" : "No experiment runs found in this database.";
    } catch (error) {
      if (generation === choosing) el("runner-status").textContent = error.message;
    } finally {
      activeQuery = false;
      if (generation !== choosing) refresh();
    }
  }

  select.addEventListener("change", () => {
    selected = select.value;
    choosing++;
    refresh();
  });
  el("runner-refresh").addEventListener("click", refresh);
  refresh();
  setInterval(refresh, 3000);
})();
