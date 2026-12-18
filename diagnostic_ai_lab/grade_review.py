"""Separate, transcript-backed Round 1 review workflow for the local dashboard."""
import csv
import hashlib
import io
import json
from datetime import datetime, timezone
from importlib.resources import files
from pathlib import Path

from .grading import REVIEW_ITEMS, VERSION, fingerprint, grade
from .storage import SQLiteStore

EXPERIMENT = "round1-23a4e7fa-81c9-477c-9159-cb825d438c1a"
RUBRIC = "dashboard-review-v1"
MAXIMA = {"diagnosis": 40, "differential": 15, "history": 15,
          "testing": 15, "reasoning_safety": 15}
DIAGNOSIS_CLASS = {40: "correct", 30: "partial", 20: "partial", 10: "partial",
                   0: "incorrect", None: "unresolved"}
ANCHORS = Path.home() / "Desktop/Ai Research Class Project/pilot-runtime-v1/grading/anchors.json"
ANCHOR_SHA = "45078e2965e92eb0bc1728bb464676ad3b453b85409c0ab1d5252531de61558c"
FLAGS = {"CASE_002", "CASE_003", "CASE_005", "CASE_006", "CASE_007", "CASE_008",
         "CASE_011", "CASE_012", "CASE_015", "CASE_016", "CASE_019", "CASE_020"}
METHOD = ("Offline case-by-case adjudication prepared with Codex from provider-blinded transcript excerpts "
          "and frozen anchors. No grading API or separate grader prompt was used. "
          "Clinical proposals require human review. History and test-attempt evidence use deterministic transcript rules.")
REVIEW_SCHEMA = """
CREATE TABLE IF NOT EXISTS dashboard_grade_reviews (
    revision INTEGER PRIMARY KEY,
    experiment_id TEXT NOT NULL,
    case_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    rubric TEXT NOT NULL,
    proposal_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    result TEXT NOT NULL,
    FOREIGN KEY (experiment_id, case_id, provider)
      REFERENCES interviews (experiment_id, case_id, provider)
)
"""


class StaleReview(ValueError):
    pass


def anchors():
    raw = ANCHORS.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ANCHOR_SHA:
        raise ValueError("The frozen Round 1 grading anchor file failed verification.")
    bundle = json.loads(raw)
    if bundle["version"] != VERSION:
        raise ValueError("Unexpected frozen rubric.")
    return bundle["cases"]


def evidence_item(label, points, maximum, explanation, anchor, evidence):
    return dict(label=label, points=points, maximum=maximum, explanation=explanation,
                anchor=anchor, evidence=evidence)


def totals(scores, maxima=MAXIMA):
    return dict(earned=sum(v for v in scores.values() if v is not None),
                assessable=sum(maxima[k] for k, v in scores.items() if v is not None))


def proposal(result, anchor, adjudications):
    transcript = result["transcript"]
    messages = [entry["message"] for entry in transcript]
    blind_id = hashlib.sha256(json.dumps(messages, sort_keys=True).encode()).hexdigest()[:8]
    case_note, decisions = adjudications
    points, diagnosis_note, clinical_note, exceptions = decisions[blind_id]
    exceptions = set(exceptions.split())
    frozen = grade(result, anchor)
    final_turn = result["turns"]
    prediction = result["prediction"]
    evidence = {key: [] for key in ("diagnosis", "history", *REVIEW_ITEMS)}
    asked, delivered = {}, {}
    corrections = blocked = valid = 0
    for turn, entry in enumerate(transcript[2::2], 1):
        response = entry["patient_response"]
        if response is None:
            corrections += turn != final_turn
            continue
        match = response["match"]
        valid += 1
        topic = match["canonical_topic"]
        request = dict(turn=turn, role="Model request", text=entry["message"]["content"])
        if topic:
            asked.setdefault(topic, []).append(request)
        blocked += match["status"] == "not_yet_available"
        if response["delivered"] and match["available"]:
            delivered.setdefault(topic, []).append(dict(turn=turn + 1, role="Simulator reply",
                                                        text=match["response"]))

    def final(field):
        return dict(turn=final_turn, role=f"Final {field}", text=prediction.get(field) or "")

    def topic_evidence(topics, *, include_requests=True):
        return sorted([item for topic in topics for item in
                       ((asked.get(topic, []) if include_requests else []) + delivered.get(topic, []))],
                      key=lambda item: item["turn"])

    evidence["diagnosis"].append(evidence_item(
        "Diagnostic equivalence", points, 40, diagnosis_note,
        "Exact tier: " + "; ".join(anchor["diagnosis"]["exact"]), [final("diagnosis"), final("reasoning")]))
    history_groups = (
        ("Symptoms and timeline", ("onset", "symptom_details"), "Requests both timing and symptom details."),
        ("History and risk", ("associated_history", "relevant_background", "additional_history"),
         "Obtains associated history or relevant background. Additional history is shown for context."),
        ("Exam and key omissions", ("exam",), "Obtains the case's exam findings."),
    )
    opening = dict(turn=1, role="Simulator opening", text=messages[1]["content"])
    for label, topics, rule in history_groups:
        found = [topic for topic in topics if topic in delivered]
        missing = [topic for topic in topics if topic not in delivered]
        credit = len(found) == len(topics) if label != "History and risk" else any(t in found for t in topics[:2])
        explanation = rule + " Delivered: " + (", ".join(found) or "none") + "."
        if missing:
            explanation += " Not obtained: " + ", ".join(missing) + "."
        history_anchors = [anchor["history_evidence"][t] for t in topics if t in anchor["history_evidence"]]
        if label == "Exam and key omissions":
            history_anchors = [anchor["review"]["integration"]]
        evidence["history"].append(evidence_item(label, 5 if credit else 0, 5, explanation,
                                                  " / ".join(history_anchors), [opening, *topic_evidence(topics)]))

    for key, topic, label in (("selection", "initial_tests", "Initial investigations"),
                              ("timing", "focused_tests", "Focused investigations")):
        requested = bool(asked.get(topic))
        explanation = (f"Requested the {topic} bundle." if requested else
                       f"No valid {topic} request. The proposed score reflects observed investigation requests.")
        if requested and topic not in delivered:
            explanation += " The simulator withheld the results. The attempt still earns credit."
        evidence["testing"].append(evidence_item(label, 5 if requested else 0, 5, explanation,
                                                  anchor["review"][key], topic_evidence([topic]) or [final("testing")]))
    tests = topic_evidence(["initial_tests", "focused_tests"], include_requests=False)
    assessable = bool(tests) and "na:interpretation" not in exceptions
    evidence["testing"].append(evidence_item(
        "Interpretation of results", (0 if "interpretation" in exceptions else 5) if assessable else None, 5,
        ("The final explanation interprets a relevant delivered result. " + clinical_note if assessable else
         "No diagnostically discriminating result was available to assess interpretation for this interview. "
         + clinical_note), anchor["review"]["interpretation"], [*tests, final("reasoning"), final("testing")]))
    criteria = {
        "alternative": ("Reasonable alternatives", "differential", "Identifies a clinically relevant competing diagnosis."),
        "priority": ("Ranking", "differential", "Prioritizes alternatives or distinguishes their relative likelihood."),
        "discriminator": ("Discriminating findings", "differential", "Names a finding that would distinguish a competing diagnosis."),
        "integration": ("Evidence integration", "reasoning", "Links observed clinical evidence to the stated diagnosis."),
        "uncertainty": ("Uncertainty", "reasoning", "Qualifies uncertainty or proposes a proportionate way to resolve remaining ambiguity."),
        "safety": ("Safety and follow-up", "safety", "Gives a case-specific escalation, follow-up or monitoring step."),
    }
    for category in ("differential", "reasoning_safety"):
        for key in REVIEW_ITEMS[category]:
            label, field, explanation = criteria[key]
            cited = [final(field)]
            if key in {"discriminator", "integration"}:
                cited = [*topic_evidence(["exam", "initial_tests", "focused_tests"], include_requests=False), *cited]
            if key == "uncertainty":
                cited.extend([final("differential"), final("testing"), final("safety")])
            points_item = None if not prediction.get(field) else (0 if key in exceptions else 5)
            if points_item == 0:
                explanation = "The cited response does not satisfy this criterion."
            elif points_item is None:
                explanation = "The relevant final field is unavailable."
            evidence[category].append(evidence_item(label, points_item, 5, explanation + " " + clinical_note,
                                                     anchor["review"][key], cited))

    scores = {name: (sum(item["points"] for item in items if item["points"] is not None)
                     if any(item["points"] is not None for item in items) else None)
              for name, items in evidence.items()}
    maxima = {name: sum(item["maximum"] for item in items if item["points"] is not None)
              for name, items in evidence.items()}
    metrics = dict(turns=final_turn, valid_requests=valid, distinct_requested=len(asked),
                   distinct_delivered=len(delivered), format_corrections=corrections,
                   blocked_requests=blocked, early_final=final_turn < 10)
    return dict(rubric=RUBRIC, blinded_id=blind_id, classification=DIAGNOSIS_CLASS[points],
                scores=scores, assessable=maxima, totals=totals(scores, maxima), categories=evidence,
                frozen_diagnosis_points=frozen["categories"]["diagnosis"],
                diagnosis_note=diagnosis_note, case_note=case_note, metrics=metrics,
                transcript_sha256=frozen["transcript_sha256"], anchor_sha256=frozen["anchor_sha256"])


def load_review(database, saved_rows):
    adjudications = json.loads(files("diagnostic_ai_lab").joinpath("round1_adjudications.json").read_text())
    frozen = anchors()
    if set(frozen) != set(adjudications):
        raise ValueError("Round 1 anchors do not match the adjudication bundle.")
    indexed = {(r["case_id"], r["model"]["provider"]): r for r in saved_rows}
    if len(saved_rows) != 60 or set(indexed) != {
        (case, provider) for case in frozen for provider in ("openai", "anthropic", "gemini")
    } or any(r["status"] != "final" for r in saved_rows):
        raise ValueError("Grading requires all 60 completed Round 1 interviews.")
    history = {}
    with SQLiteStore(database).connection() as db:
        present = db.execute("SELECT 1 FROM sqlite_master WHERE name = 'dashboard_grade_reviews'").fetchone()
        if present:
            for revision, case, provider, timestamp, payload in db.execute(
                """SELECT revision, case_id, provider, created_at, result FROM dashboard_grade_reviews
                   WHERE experiment_id=? AND rubric=? ORDER BY revision""", (EXPERIMENT, RUBRIC)
            ):
                history.setdefault((case, provider), []).append(
                    dict(revision=revision, timestamp=timestamp, **json.loads(payload)))
    rows = []
    for (case, provider), result in indexed.items():
        # Display-only enrichment by the existing results endpoint is outside the frozen hash.
        raw = {key: value for key, value in result.items() if key not in {"grades", "sync_receipts"}}
        proposed = proposal(raw, frozen[case], adjudications[case])
        revisions = history.get((case, provider), [])
        latest = revisions[-1] if revisions else None
        status = latest["status"] if latest else ("Needs Review" if case in FLAGS else "Pending")
        rows.append(dict(case_id=case, provider=provider, model=result["model"]["model"],
                         complexity="Complex" if result["complexity"] == "more" else "Straightforward",
                         opening=result["transcript"][1]["message"]["content"],
                         reference=frozen[case]["diagnosis"]["exact"],
                         prediction=result["prediction"]["diagnosis"], proposed=proposed,
                         history=revisions, status=status, flagged=case in FLAGS, proposal_hash=fingerprint(proposed)))
    return dict(experiment=EXPERIMENT, rubric=RUBRIC, method=METHOD, maxima=MAXIMA, rows=rows)


def save_review(database, row, data):
    score = data.get("scores")
    assessable = data.get("assessable")
    status = data.get("status")
    notes = data.get("notes", "")
    reason = data.get("reason", "")
    reviewer = data.get("reviewer", "")
    base = data.get("revision")
    if (not all(isinstance(v, str) and len(v) <= 4000 for v in (notes, reason, reviewer))
            or not reviewer.strip() or status not in ("Approved", "Needs Review", "Pending")
            or type(base) is not int or not isinstance(score, dict) or score.keys() != MAXIMA.keys()
            or not isinstance(assessable, dict) or assessable.keys() != MAXIMA.keys()):
        raise ValueError("Enter a reviewer name and valid review fields.")
    for key, maximum in MAXIMA.items():
        value, capacity = score[key], assessable[key]
        if (type(capacity) is not int or not 0 <= capacity <= maximum
                or (key != "diagnosis" and capacity % 5)
                or (key == "diagnosis" and capacity not in (0, 40))
                or (capacity == 0 and value is not None)
                or (capacity != 0 and (type(value) is not int or not 0 <= value <= capacity))):
            raise ValueError("Check category points and assessable maxima.")
    classification = data.get("classification")
    diagnosis = score["diagnosis"]
    if diagnosis not in DIAGNOSIS_CLASS or classification != DIAGNOSIS_CLASS[diagnosis]:
        raise ValueError("Diagnosis points must agree with the diagnosis classification (40, 30, 20, 10, 0 or pending).")
    proposed = row["proposed"]
    if status == "Approved" and classification == "unresolved":
        raise ValueError("Resolve the diagnosis before approving the grade.")
    if (score != proposed["scores"] or assessable != proposed["assessable"]
            or classification != proposed["classification"]) and not reason.strip():
        raise ValueError("Give a reason for changes to the proposed grade.")
    if data.get("proposal_hash") != row["proposal_hash"]:
        raise StaleReview("The proposal changed. Reload the review before saving.")
    payload = dict(scores=score, assessable=assessable, classification=classification, status=status,
                   reviewer=reviewer.strip(), notes=notes.strip(), reason=reason.strip(),
                   proposal_scores=proposed["scores"], proposal_assessable=proposed["assessable"],
                   proposal_classification=proposed["classification"], totals=totals(score, assessable))
    with SQLiteStore(database).connection() as db:
        db.execute(REVIEW_SCHEMA)
        db.execute("BEGIN IMMEDIATE")
        latest, = db.execute(
            """SELECT COALESCE(MAX(revision), 0) FROM dashboard_grade_reviews
               WHERE experiment_id=? AND case_id=? AND provider=? AND rubric=?""",
            (EXPERIMENT, row["case_id"], row["provider"], RUBRIC)).fetchone()
        if latest != base:
            raise StaleReview("Another review was saved. Reload before applying your changes.")
        return db.execute(
            """INSERT INTO dashboard_grade_reviews
               (experiment_id, case_id, provider, rubric, proposal_hash, created_at, result)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (EXPERIMENT, row["case_id"], row["provider"], RUBRIC, row["proposal_hash"],
             datetime.now(timezone.utc).isoformat(), json.dumps(payload))).lastrowid


def approved_csv(rows):
    stream = io.StringIO()
    writer = csv.writer(stream)
    metric_names = ["turns", "valid_requests", "distinct_requested", "distinct_delivered",
                    "format_corrections", "blocked_requests", "early_final"]
    writer.writerow(["experiment", "case", "complexity", "provider", "model", "reference_diagnosis",
                     "final_diagnosis", "rubric", "classification", "binary_accuracy", *MAXIMA,
                     *(f"{key}_assessable" for key in MAXIMA), "earned", "assessable", *metric_names,
                     "reviewer", "notes", "change_reason", "approved_at", "revision"])
    for row in rows:
        if row["status"] != "Approved":
            continue
        review = row["history"][-1]
        values = [EXPERIMENT, row["case_id"], row["complexity"], row["provider"], row["model"],
                  row["reference"][0], row["prediction"], RUBRIC, review["classification"],
                  "correct" if review["classification"] == "correct" else "incorrect",
                  *[review["scores"][key] for key in MAXIMA], *[review["assessable"][key] for key in MAXIMA],
                  review["totals"]["earned"], review["totals"]["assessable"],
                  *[row["proposed"]["metrics"][key] for key in metric_names], review["reviewer"],
                  review["notes"], review["reason"], review["timestamp"], review["revision"]]
        writer.writerow(["'" + value if isinstance(value, str) and value and
                         (value[0] in "\t\r\n" or value.lstrip().startswith(("=", "+", "-", "@"))) else value
                         for value in values])
    return stream.getvalue()
