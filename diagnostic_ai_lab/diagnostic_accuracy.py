"""Diagnosis-only comparisons and append-only correctness reviews."""
from datetime import datetime, timezone
from statistics import mean

from .grade_review import EXPERIMENT, StaleReview, load_review
from . import independent_review as blind

CLASSIFICATIONS = ("Correct", "Partially Correct", "Incorrect", "Requires Adjudication")
CASE_LIMITATIONS = {
    "CASE_001": "The frozen evidence describes subpleural nodules of similar density to the implant. It does not establish lymphatic deposition or tissue-confirmed pulmonary silicone.",
    "CASE_002": "The frozen facts do not establish iodine attribution or document fulminant hemodynamic severity.",
    "CASE_005": "The frozen imaging describes ventricular enlargement and enhancing lesions. It does not explicitly establish vasculitis.",
    "CASE_007": "The frozen evidence supports small-bowel obstruction but does not establish a trans-mesenteric defect or determine its exact cause.",
    "CASE_008": "The frozen imaging describes blood in several compartments without naming all of the compartments required by one exact reference label.",
    "CASE_016": "The frozen findings do not establish class 4 extent or fully resolve internal versus external origin.",
}
TRANSCRIPT_LIMITATIONS = {
    "CASE_002": ("focused_tests", "Cardiac MRI and thyroid results were absent from this interview."),
    "CASE_005": ("focused_tests", "Neuroimaging and TB PCR were absent from this interview."),
    "CASE_008": ("focused_tests", "CTA aneurysm localization was absent from this interview."),
    "CASE_011": ("focused_tests", "Confirmatory MRI was absent from this interview."),
    "CASE_015": ("focused_tests", "The diagnostic histology was absent from this interview."),
    "CASE_016": ("initial_tests", "The dental radiographs were absent from this interview."),
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS diagnostic_correctness_reviews (
    revision INTEGER PRIMARY KEY, experiment_id TEXT NOT NULL, case_id TEXT NOT NULL,
    provider TEXT NOT NULL, classification TEXT NOT NULL, reviewer TEXT NOT NULL,
    notes TEXT NOT NULL, reviewed_at TEXT NOT NULL,
    FOREIGN KEY (experiment_id, case_id, provider)
        REFERENCES interviews (experiment_id, case_id, provider)
)
"""


def classify(points):
    if points is None:
        return CLASSIFICATIONS[3]
    if points == 40:
        return CLASSIFICATIONS[0]
    return CLASSIFICATIONS[1] if points else CLASSIFICATIONS[2]


def assessment(points, overall, evidence, explanation):
    return dict(points=points, overall=overall, classification=classify(points),
                evidence=evidence, explanation=explanation)


def summarize(rows, source):
    counts = dict.fromkeys(CLASSIFICATIONS, 0)
    scores, totals = [], []
    for row in rows:
        grade = row[source] if source != "review" else None
        classification = grade["classification"] if grade else row["classification"]
        counts[classification] += 1
        if grade and grade["points"] is not None:
            scores.append(grade["points"])
        if grade and grade["overall"]["assessable"] == 100:
            totals.append(grade["overall"]["earned"])
    assessed = len(rows) - counts[CLASSIFICATIONS[3]]
    return dict(counts=counts, assessable=assessed,
                accuracy=100 * counts[CLASSIFICATIONS[0]] / assessed if assessed else None,
                mean_diagnosis=mean(scores) if scores else None,
                mean_overall=mean(totals) if totals else None,
                overall_count=len(totals))


def load(database, saved):
    originals = load_review(database, saved)
    independent = blind.state(database, saved, lambda: originals, comparison=True)
    if not independent.get("complete"):
        return dict(ready=False, imported=independent.get("imported", 0))
    responses = {(r["case_id"], r["provider"]): r["response_id"] for r in independent["comparison"]}
    transcripts = blind.packet_index(independent["packet"])
    claude = {(r["case_id"], r["response_id"]): next(
        e["grade"] for e in reversed(r["revisions"]) if e["kind"] == "claude")
        for r in independent["history"]}
    delivered = {(r["case_id"], r["model"]["provider"]): {
        evidence["match"]["canonical_topic"] for entry in r["transcript"]
        if (evidence := entry.get("patient_response")) and evidence["delivered"] and evidence["match"]["available"]
    } for r in saved}
    history = {}
    with blind.open_tables(database) as conn:
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='diagnostic_correctness_reviews'").fetchone():
            for revision, case, provider, classification, reviewer, notes, timestamp in conn.execute(
                """SELECT revision, case_id, provider, classification, reviewer, notes, reviewed_at
                   FROM diagnostic_correctness_reviews WHERE experiment_id=? ORDER BY revision""", (EXPERIMENT,)
            ):
                history.setdefault((case, provider), []).append(dict(revision=revision,
                    classification=classification, reviewer=reviewer, notes=notes, timestamp=timestamp))
    rows = []
    for row in originals["rows"]:
        case, provider = row["case_id"], row["provider"]
        key = (case, provider)
        blind_key = (case, responses[key])
        proposed = row["proposed"]
        original = proposed["categories"]["diagnosis"][0]
        second = claude[blind_key]
        criterion = second["criteria"]["equivalence"]
        left = assessment(original["points"], proposed["totals"], original["evidence"], original["explanation"])
        right = assessment(criterion["score"], dict(earned=second["total"], assessable=second["assessable"]),
                           criterion["excerpts"], criterion["explanation"])
        limitation = TRANSCRIPT_LIMITATIONS.get(case)
        missing = limitation[1] if limitation and limitation[0] not in delivered[key] else None
        disagreement = left["points"] != right["points"]
        base = CLASSIFICATIONS[3] if disagreement or case in CASE_LIMITATIONS or missing else left["classification"]
        revisions = history.get(key, [])
        rows.append(dict(case_id=case, provider=provider, reference=row["reference"], prediction=row["prediction"],
                         codex=left, claude=right, disagreement=disagreement, proposed_classification=base,
                         classification=revisions[-1]["classification"] if revisions else base,
                         case_limitation=CASE_LIMITATIONS.get(case), transcript_limitation=missing,
                         history=revisions, transcript=transcripts[blind_key]["transcript"]))
    summaries = {source: {provider: summarize([r for r in rows if r["provider"] == provider], source)
                          for provider in ("openai", "anthropic", "gemini")}
                 for source in ("codex", "claude", "review")}
    return dict(ready=True, rows=rows, summaries=summaries)


def save(database, saved, data):
    case, provider = data.get("case_id"), data.get("provider")
    classification, reviewer, notes = data.get("classification"), data.get("reviewer"), data.get("notes")
    if (classification not in CLASSIFICATIONS or not isinstance(reviewer, str)
            or not 0 < len(reviewer.strip()) <= 150 or not isinstance(notes, str) or len(notes) > 8000
            or type(data.get("revision")) is not int):
        raise ValueError("Choose a classification and enter a reviewer name.")
    state = load(database, saved)
    row = next((row for row in state.get("rows", []) if
                (row["case_id"], row["provider"]) == (case, provider)), None)
    if row is None:
        raise ValueError("Choose a completed diagnosis comparison.")
    with blind.open_tables(database) as conn:
        conn.execute(SCHEMA)
        conn.execute("BEGIN IMMEDIATE")
        latest, = conn.execute("""SELECT COALESCE(MAX(revision), 0) FROM diagnostic_correctness_reviews
            WHERE experiment_id=? AND case_id=? AND provider=?""", (EXPERIMENT, case, provider)).fetchone()
        if latest != data["revision"]:
            raise StaleReview("The classification changed. Reload before approving.")
        return conn.execute("""INSERT INTO diagnostic_correctness_reviews
            (experiment_id, case_id, provider, classification, reviewer, notes, reviewed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)""", (EXPERIMENT, case, provider, classification,
            reviewer.strip(), notes.strip(), datetime.now(timezone.utc).isoformat())).lastrowid
