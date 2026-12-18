"use strict";

const byId = (id) => document.getElementById(id);
const runs = byId("runs");
const experiments = byId("experiments");
const feed = byId("feed");
let currentRun = "";
let offset = 0;
let followLatest = true;
let generation = 0;

function append(parent, tag, text) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  parent.append(element);
  return element;
}

async function get(path, params = {}) {
  const query = new URLSearchParams(params);
  const response = await fetch(path + (query.size ? "?" + query : ""));
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Monitor request failed.");
  return data;
}

function selectRun(run) {
  currentRun = run;
  runs.value = run;
  offset = 0;
  generation++;
  feed.replaceChildren();
  byId("status").textContent = run ? "Loading interview events…" : "Waiting for the runner.";
}

function matchDescription(canonical, status) {
  const statuses = {
    available: "available",
    not_yet_available: "not yet available",
    unknown: "unknown topic",
    ambiguous: "ambiguous topic",
    protected: "protected topic",
  };
  return [canonical, statuses[status]].filter(Boolean).join(" · ");
}

function showEvent(event) {
  const who = [event.case_id, event.provider, event.model].filter(Boolean).join(" · ");
  const turn = event.turn ? "Turn " + event.turn + " of " + event.max_turns : "";
  const context = [who, turn].filter(Boolean).join(" · ");
  const status = byId("status");
  let label;
  let content;
  switch (event.kind) {
    case "run_started": label = "Experiment started"; content = event.experiment_id; break;
    case "interview_started": label = "Interview started"; break;
    case "opening": label = "Patient opening"; content = event.text; break;
    case "turn": status.textContent = context + " · Waiting for model"; return;
    case "question": label = "Model question topic"; content = event.text; break;
    case "response":
      label = event.delivered ? "Patient response" : "Patient response · turn limit reached before sending";
      content = event.text;
      break;
    case "diagnosis": label = "Final diagnosis · " + event.diagnosis; content = event.rationale; break;
    case "invalid_reply": label = "Invalid model response"; content = event.text; break;
    case "retry":
      label = "Retry scheduled";
      content = event.reason + " · Attempt " + event.next_attempt + " in " + event.delay_seconds + "s";
      break;
    case "error": label = "Interview failed"; content = event.message; break;
    case "interview_saved":
      label = event.status === "turn_limit" ? "Turn limit reached · transcript saved" : "Interview saved";
      break;
    case "interview_skipped": label = "Already saved · skipped"; break;
    case "run_finished":
      label = "Experiment finished";
      content = event.completed + " saved · " + event.skipped + " skipped · " + event.failed + " failed";
      break;
    case "run_failed": label = "Experiment stopped"; content = event.message; break;
    default: return;
  }
  status.textContent = [context, label, event.kind === "run_finished" ? content : ""].filter(Boolean).join(" · ");
  const card = append(feed, "article");
  card.dataset.kind = event.kind;
  append(card, "strong", label);
  if (content) append(card, "p", content);
  if (event.kind === "response" && event.match_status) {
    append(card, "small", matchDescription(event.canonical_topic, event.match_status));
  }
  append(card, "small", [context, new Date(event.timestamp).toLocaleTimeString()].filter(Boolean).join(" · "));
}

async function poll() {
  try {
    const state = await get("/api/runs");
    byId("database").textContent = state.database;
    if (state.runs.length) {
      const selection = followLatest ? state.runs[0].id : currentRun;
      if (runs.options.length !== state.runs.length || runs.options[0].value !== state.runs[0].id) {
        runs.replaceChildren(...state.runs.map((run) =>
          new Option(run.experiment_id + " · " + new Date(run.timestamp).toLocaleString(), run.id)));
      }
      if (currentRun !== selection) selectRun(selection);
      runs.value = currentRun;
      const requestedGeneration = generation;
      const batch = await get("/api/events", {run: currentRun, offset});
      if (requestedGeneration === generation) {
        batch.events.forEach(showEvent);
        offset = batch.offset;
      }
    }
  } catch (error) {
    byId("status").textContent = error.message + " Retrying monitor connection.";
  } finally {
    setTimeout(poll, 700);
  }
}

let savedGeneration = 0;
async function loadSaved(refreshList) {
  const status = byId("saved-status");
  const transcripts = byId("transcripts");
  const generation = ++savedGeneration;
  try {
    if (refreshList) {
      const previous = experiments.value;
      const names = await get("/api/saved");
      if (generation !== savedGeneration) return;
      experiments.replaceChildren(...names.map((name) => new Option(name, name)));
      if (names.includes(previous)) experiments.value = previous;
    }
    if (!experiments.value) {
      transcripts.replaceChildren();
      status.textContent = "No saved interviews yet.";
      return;
    }
    const rows = await get("/api/saved", {experiment: experiments.value});
    if (generation !== savedGeneration) return;
    transcripts.replaceChildren();
    status.textContent = rows.length + " saved interviews";
    for (const row of rows) {
      const details = append(transcripts, "details");
      const outcome = row.prediction ? row.prediction.diagnosis : "No final diagnosis";
      append(details, "summary", [row.case_id, row.model.provider, outcome].join(" · "));
      append(details, "small", [row.model.model, row.turns + " turns", new Date(row.finished_at).toLocaleString()].join(" · "));
      if (row.prediction) append(details, "p", row.prediction.reasoning);
      for (const grade of row.grades || []) {
        const card = append(details, "article");
        const status = {pending_review: "Pending review", unassessable: "Unassessable",
          provisional: grade.total == null ? "Provisional · diagnosis unresolved" : grade.total + " / 100 · provisional"}[grade.status];
        append(card, "strong", [grade.version, status || grade.total + " / 100"].join(" · "));
        append(card, "p", Object.entries(grade.categories).map(([name, score]) =>
          name.replaceAll("_", " ") + " " + score).join(" · "));
      }
      for (const entry of row.transcript) {
        const card = append(details, "article");
        append(card, "strong", {system: "System instructions", user: "Patient / runner", assistant: "Model"}[entry.message.role]);
        append(card, "pre", entry.message.content);
        if (entry.patient_response) {
          const {match, delivered} = entry.patient_response;
          append(card, "small", [
            matchDescription(match.canonical_topic, match.status),
            delivered ? "" : "not sent before turn limit",
          ].filter(Boolean).join(" · "));
          if (!delivered) append(card, "p", match.response);
        }
      }
    }
  } catch (error) {
    if (generation === savedGeneration) status.textContent = error.message;
  }
}

runs.addEventListener("change", () => { followLatest = false; selectRun(runs.value); });
byId("follow").addEventListener("click", () => { followLatest = true; });
experiments.addEventListener("change", () => loadSaved(false));
byId("refresh").addEventListener("click", () => loadSaved(true));
for (const tab of ["live", "saved"]) {
  byId(tab + "-tab").addEventListener("click", () => {
    for (const view of ["live", "saved"]) {
      byId(view).hidden = view !== tab;
      byId(view + "-tab").setAttribute("aria-pressed", String(view === tab));
    }
    if (tab === "saved") loadSaved(true);
  });
}
poll();
