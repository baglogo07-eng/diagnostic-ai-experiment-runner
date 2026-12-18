"use strict";

(() => {
  const el = id => document.getElementById(id);
  const route = "/api/research-analysis";
  const sources = ["Codex original", "Human approved", "Claude independent"];
  const chartNames = {
    accuracy: "Diagnostic accuracy by case complexity", diagnostic: "Diagnostic correctness by grader",
    categories: "Mean scores across the five rubric categories", heatmap: "Model-by-category score differences",
    overall: "Overall scores by grader", differences: "Case-level overall differences",
    efficiency: "Turns to final diagnosis", topics: "Interview topics by case and model",
  };
  let analysis;

  function add(parent, tag, content, css) {
    const node = document.createElement(tag);
    if (content != null) node.textContent = content;
    if (css) node.className = css;
    parent.append(node);
    return node;
  }

  function details(parent, title) {
    const node = add(parent, "details");
    add(node, "summary", title);
    return node;
  }

  function link(parent, title, path) {
    add(parent, "a", title, "runner-link").href = path;
  }

  function pretty(value) {
    if (value == null) return "—";
    return typeof value === "number" && !Number.isInteger(value) ? value.toFixed(2) : String(value);
  }

  function table(parent, headers, rows) {
    const grid = add(add(parent, "div", null, "table-wrap"), "table");
    const heading = add(add(grid, "thead"), "tr");
    headers.forEach(header => add(heading, "th", header));
    const body = add(grid, "tbody");
    for (const values of rows) {
      const row = add(body, "tr");
      values.forEach(value => add(row, "td", pretty(value)));
    }
    return body;
  }

  function gradeText(grade) {
    return grade ? grade.totals.earned + " / " + grade.totals.assessable : "Missing";
  }

  function openCase(id) {
    el("research-case").value = id;
    deepDive();
    el("research-deep-dive").focus();
  }

  function findings() {
    const root = el("research-findings");
    root.replaceChildren();
    const v = analysis.verification;
    add(root, "h2", "Verified findings");
    add(root, "p", v.interviews + " completed interviews · " + v.approved + " approved original grades · " +
      v.imported + " imported Claude grades · " + v.independent_approved + " independent grades approved");
    add(root, "p", v.manually_adjudicated + " diagnosis-only approvals. Human correctness uses those approvals " +
      "where present and the diagnosis tier from the approved overall grade elsewhere.");
    add(root, "p", "Unresolved diagnoses · " + Object.entries(v.unresolved).map(([s, n]) => s + " " + n).join(" · "));
    const rates = analysis.datasets.accuracy.filter(r => r.complexity === "All" && r.source !== sources[0]);
    table(root, ["Source", "Model", "Correct / assessable", "Accuracy %", "Wilson 95% interval (%)"],
      rates.map(r => [r.source, r.model, r.correct + " / " + r.assessable, r.percent,
        r.low == null ? null : pretty(r.low) + " to " + pretty(r.high)]));
    const flagged = analysis.rows.filter(row => row.flags.length);
    add(root, "p", flagged.length + " interviews flagged across " + new Set(flagged.map(r => r.case)).size + " cases.");
    add(root, "p", "These paired results describe 20 simulated cases. They do not establish clinical validity or generalization to other diagnoses.", "hint");
  }

  function charts() {
    const root = el("research-charts");
    for (const [name, title] of Object.entries(chartNames)) {
      const panel = details(root, title);
      panel.className = "research-chart";
      panel.open = name === "accuracy";
      const actions = add(panel, "div", null, "row");
      const url = route + ".svg?chart=" + name;
      link(actions, "Download SVG", url + "&download=1");
      link(actions, "Download chart CSV", route + ".csv?dataset=" + (name === "heatmap" ? "score_agreement" : name));
      const image = add(panel, "img");
      image.loading = "lazy";
      image.alt = title;
      image.src = url;
    }
  }

  function flags() {
    const root = el("research-flags");
    root.replaceChildren();
    const selected = [...analysis.rows.filter(r => r.flags.length)].sort((a,b) =>
      (a.case === "CASE_002" ? -1 : 0) - (b.case === "CASE_002" ? -1 : 0) ||
      Math.abs(b.total_delta ?? 0) - Math.abs(a.total_delta ?? 0));
    const body = table(root, ["Case", "Model", "Human", "Claude", "Claude − human", "Flags"],
      selected.map(r => [r.case, r.model, gradeText(r.grades[sources[1]]), gradeText(r.grades[sources[2]]),
        r.total_delta, r.flags.join(" · ")]));
    selected.forEach((r, index) => {
      const cell = body.rows[index].cells[0];
      cell.replaceChildren();
      const button = add(cell, "button", r.case, "secondary");
      button.addEventListener("click", () => openCase(r.case));
    });
  }

  function sourceEvidence(card, row) {
    const codex = details(card, "Codex scoring explanations and citations");
    for (const items of Object.values(row.grades[sources[0]].categories)) {
      for (const item of items) {
        add(codex,"h4",item.label + " · " + (item.points ?? "N/A") + " / " + item.maximum);
        add(codex,"p",item.explanation);
        for (const e of item.evidence) add(codex,"div","Turn " + e.turn + " · " + e.role + "\n" + e.text,"grading-evidence");
      }
    }
    const human = row.grades[sources[1]];
    if (human) {
      const decision = details(card, "Human approval and adjudication notes");
      add(decision,"p","Approved by " + human.reviewer);
      for (const item of [human.reason,human.notes,row.manual?.notes]) if (item) add(decision,"p",item);
      if (!human.notes && !human.reason && !row.manual?.notes) add(decision,"p","No separate reviewer explanation was recorded.");
      if (row.manual) add(decision,"p","Diagnosis-only approval by " + row.manual.reviewer);
    }
    const independent = details(card,"Claude scoring explanations and citations");
    for (const [key,item] of Object.entries(row.grades[sources[2]].criteria)) {
      add(independent,"h4",(key === "uncertainty" ? "Justification of Diagnostic Certainty" : key.replaceAll("_"," ")) +
        " · " + (item.score ?? "N/A"));
      add(independent,"p",item.explanation);
      for (const e of item.excerpts) add(independent,"div","Turn " + e.turn + "\n" + e.quote,"grading-evidence");
    }
    if (row.grades[sources[2]].flags.length) add(independent,"p",row.grades[sources[2]].flags.join(" · "),"notice");
  }

  function deepDive() {
    const root = el("research-details");
    root.replaceChildren();
    const rows = analysis.rows.filter(r => r.case === el("research-case").value);
    const [caseRow] = rows;
    add(root,"h3",caseRow.case + " · " + caseRow.complexity);
    add(root,"p","Patient opening · " + caseRow.opening);
    add(root,"p","Reference · " + caseRow.reference.join(" / "));
    if (caseRow.limitation) add(root,"p",caseRow.limitation,"notice");
    const eligible = rows.filter(r => r.grades[sources[1]]);
    for (const [i, left] of eligible.entries()) {
      const delivered = row => Object.keys(row.topics).filter(topic => row.topics[topic].includes("Delivered")).join(", ");
      for (const right of eligible.slice(i+1)) {
        if (delivered(left) === delivered(right) && left.grades[sources[1]].classification !== right.grades[sources[1]].classification) {
          add(root,"p",left.model + " and " + right.model + " received the same topic set but have different approved diagnosis classifications.","notice");
        }
      }
    }
    const grid = add(root,"div",null,"grading-grid");
    for (const r of rows) {
      const card = add(grid,"article",null,"grading-card");
      add(card,"h3",r.model);
      add(card,"p","Final diagnosis · "+r.final.diagnosis);
      add(card,"p","Differential · "+r.final.differential);
      add(card,"p","Reasoning · "+r.final.reasoning);
      add(card,"p","Safety · "+r.final.safety);
      table(card,["Grader","Diagnosis /40","Classification","Overall"],sources.map(s => {
        const grade = r.grades[s];
        return [s,grade?.scores.diagnosis,grade?.classification, gradeText(grade)];
      }));
      if (r.flags.length) add(card,"p",r.flags.join(" · "),"notice");
      if (r.total_delta != null) add(card,"p","Claude minus human overall · " + r.total_delta + " points");
      table(card,["Category","Claude − human"],Object.entries(r.category_deltas));
      const blocks = r.metrics.blocked_requests;
      const misses = Object.entries(r.topics).filter(([,st]) => !st.includes("Delivered")).map(([k])=>k.replaceAll("_"," "));
      add(card,"p",r.metrics.turns+" turns · "+r.metrics.valid_requests+" valid requests · "+blocks+
        " timing blocks · "+r.metrics.format_corrections+" formatting corrections");
      add(card,"p",(r.metrics.early_final ? "Final before turn 10. " : "") +
        (misses.length ? "Topics not delivered · " + misses.join(", ") : "All topics delivered."),"hint");
      const timeline = details(card,"Turn-by-turn evidence before diagnosis");
      for (const entry of r.timeline) {
        add(timeline,"h4","Turn " + entry.turn + (entry.request ? " · " + entry.request + " · " + entry.status : ""));
        add(timeline,"div",entry.simulator,"grading-evidence");
        add(timeline,"div",entry.answer,"grading-evidence");
      }
      sourceEvidence(card,r);
    }
  }

  function statistics() {
    const root = el("research-statistics");
    const captions = {
      patterns: "Observed examples from saved requests and human-approved classifications. Early final excludes turn 10.",
      paired: "Paired accuracy differences in percentage points. Adjusted paired Wald 95% intervals use one added discordant pair in each direction. Unresolved and missing pairs are excluded.",
      agreement: "Exact three-class agreement and unweighted Cohen’s kappa. Only interviews classified by both human and Claude are included.",
      score_agreement: "Claude minus human. Each category uses paired, fully assessable scores for that category.",
      rankings: "Rankings use the same cases with complete overall grades for all three graders and all three models.",
      efficiency: "Turns, valid requests, distinct requested and delivered topics, timing blocks, formatting corrections and early finals. Totals count early finals and the other recorded events separately.",
      turns: "Counts by turn and human-approved correctness classification. Turns never enter scores.",
      diagnostic: "Classification counts including unresolved and missing cases.",
      accuracy: "Proportions and Wilson 95% intervals for all cases and both complexity strata.",
    };
    for (const [key, caption] of Object.entries(captions)) {
      const block = details(root,key.replaceAll("_"," ").replace(/^./,c=>c.toUpperCase()));
      add(block,"p",caption);
      link(block,"Download CSV",route+".csv?dataset="+key);
      let rows = analysis.datasets[key];
      if (key === "rankings") rows = [...rows].sort((a,b)=>a.source.localeCompare(b.source)||(b.mean??-1)-(a.mean??-1));
      if (rows.length) table(block,Object.keys(rows[0]).map(k=>k.replaceAll("_"," ")),rows.map(r=>Object.values(r)));
    }
  }

  async function load() {
    if (analysis) return;
    const status = el("research-status");
    status.textContent = "Loading verified Round 1 data…";
    try {
      const response = await fetch(route);
      const result = await response.json();
      if (!response.ok) throw Error(result.error);
      analysis = result;
      const picker = el("research-case");
      for (const id of [...new Set(analysis.rows.map(r=>r.case))].sort()) add(picker,"option",id).value=id;
      picker.value="CASE_002";
      findings();
      charts();
      flags();
      deepDive();
      statistics();
      status.textContent="";
    } catch (error) {
      analysis = null;
      status.textContent=error.message;
    }
  }

  el("research-case").addEventListener("change", deepDive);
  document.querySelector('[data-tab="research-analysis"]').addEventListener("click", () => {
    history.replaceState(null,"","#research-analysis");
    load();
  });
  for (const button of document.querySelectorAll(".nav button:not([data-tab=research-analysis])")) {
    button.addEventListener("click",()=>{
      if (location.hash === "#research-analysis") history.replaceState(null,"",location.pathname);
    });
  }
  if (location.hash === "#research-analysis") load();
})();
