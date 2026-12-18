"""Offline, versioned research grading. This module performs no network I/O."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .approved_aliases import apply_approval
from .cases import normalized, read_json
from .storage import SQLiteStore

VERSION = "research-rubric-v1"
SCORER_REVISION = "approved-aliases-v1"
TIERS = {"exact": 40, "entity": 30, "syndrome": 20}
REVIEW_ITEMS = {
    "differential": ("alternative", "priority", "discriminator"),
    "testing": ("selection", "timing", "interpretation"),
    "reasoning_safety": ("integration", "uncertainty", "safety"),
}


def fingerprint(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def grade(result: dict[str, Any], anchor: dict[str, Any],
          review: dict[str, Any] | None = None, *, provisional: bool = False) -> dict[str, Any]:
    prediction = result["prediction"] or {}
    diagnosis = normalized(prediction.get("diagnosis", ""))
    tiers = {normalized(label): points for tier, points in TIERS.items() for label in anchor["diagnosis"][tier]}
    requested = {
        evidence["match"]["canonical_topic"]
        for entry in result["transcript"]
        if (evidence := entry.get("patient_response")) and evidence["delivered"] and evidence["match"]["available"]
    }
    history = {topic: 3 * (topic in requested) for topic in anchor["history"]}
    if len(history) != 5 or sum(map(len, anchor["diagnosis"].values())) != len(tiers):
        raise ValueError("Expected five distinct history anchors and disjoint non-repeated diagnosis tiers")
    if not anchor["diagnosis"]["exact"] or set(anchor["review"]) != {
        item for items in REVIEW_ITEMS.values() for item in items
    }:
        raise ValueError("Missing exact diagnosis or required clinical review anchors")
    diagnosis_points = tiers.get(diagnosis) if diagnosis else 0
    score = {"diagnosis": diagnosis_points, "history": sum(history.values())}
    transcript_hash = fingerprint(result)
    anchor_hash = fingerprint(anchor)
    review_digest = fingerprint(review) if review is not None else None
    structured = all(prediction.get(field) for field in ("differential", "testing", "safety"))
    if not structured and review is not None:
        raise ValueError("Cannot finalize a clinical grade without structured final responses")
    review_evidence = {}
    confirmed_nonmatch = False
    if review is not None:
        if (review.get("transcript_sha256") != transcript_hash or review.get("anchor_sha256") != anchor_hash
                or not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip()):
            raise ValueError("Review requires a reviewer and the matching transcript and anchor hashes")
        if not provisional and diagnosis_points is None and review.get("confirmed_nonmatch") is True:
            score["diagnosis"] = 0
            confirmed_nonmatch = True
        items = review.get("items", {})
        if set(items) != set(anchor["review"]):
            raise ValueError("A completed review requires all nine clinical assessments")
        for category, names in REVIEW_ITEMS.items():
            valid = []
            for name in names:
                item = items[name]
                evidence = item.get("transcript_entries", [])
                if (type(item.get("met")) is not bool or not evidence
                        or any(type(i) is not int or not 1 <= i < len(result["transcript"]) for i in evidence)):
                    raise ValueError("Each review item requires a boolean and real transcript entry indices")
                if not any(result["transcript"][i]["message"]["role"] == "assistant" for i in evidence):
                    raise ValueError("A clinical review item must cite at least one model response")
                review_evidence[name] = {"met": item["met"], "transcript_entries": evidence}
                if provisional:
                    review_evidence[name].update(confidence=item["confidence"], citations=item["citations"])
                valid.append(item["met"])
            score[category] = 5 * sum(valid)
    if provisional:
        status = "provisional"
    elif review is not None and score["diagnosis"] is not None:
        status = "graded"
    elif structured:
        status = "pending_review"
    else:
        status = "unassessable"
    diagnosis_status = ("missing" if not diagnosis else "confirmed_nonmatch" if confirmed_nonmatch
                        else "unresolved" if diagnosis_points is None else "matched")
    total = (sum(score.values()) if status in {"graded", "provisional"} and score["diagnosis"] is not None
             else None)
    return {
        "case_id": result["case_id"], "provider": result["model"]["provider"],
        "version": VERSION, "scorer_revision": SCORER_REVISION, "status": status, "categories": score, "history_items": history,
        "total": total, "diagnosis_status": diagnosis_status,
        "evaluator": review.get("evaluator") if provisional and review else None,
        "confidence": min(item["confidence"] for item in review_evidence.values()) if provisional else None,
        "transcript_sha256": transcript_hash, "anchor_sha256": anchor_hash,
        "review_sha256": review_digest, "reviewer": review["reviewer"] if review is not None else None,
        "review_items": review_evidence,
    }


def grade_run(store: SQLiteStore, run_id: str, anchor_path: Path,
              review_path: Path | None, *, aliases_path: Path | None = None,
              evaluator: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = None
              ) -> list[dict[str, Any]]:
    if store.manifest(run_id).get("protocol_version") != 3:
        raise ValueError("Research grading requires a research-protocol run")
    bundle = read_json(anchor_path)
    if bundle["version"] != VERSION:
        raise ValueError("Unexpected grading rubric version")
    if evaluator is not None and review_path is not None:
        raise ValueError("Automated and human reviews must be saved separately")
    approvals = read_json(aliases_path) if aliases_path else {"version": VERSION, "cases": {}}
    if approvals.get("version") != VERSION or set(approvals["cases"]) - set(bundle["cases"]):
        raise ValueError("Alias approvals must reference this rubric and its existing case IDs")
    reviews = read_json(review_path) if review_path else {}
    results = store.results(run_id)
    available = {f'{row["case_id"]}/{row["model"]["provider"]}' for row in results}
    if set(reviews) - available:
        raise ValueError("Review file has entries outside this run")
    prepared = []
    for result in results:
        case = result["case_id"]
        if case not in bundle["cases"]:
            raise ValueError(f"Missing approved-format grading anchor for {case}")
        anchor = bundle["cases"][case]
        if case in approvals["cases"]:
            anchor = apply_approval(anchor, approvals["cases"][case], fingerprint(anchor))
        if evaluator is not None and "clinical_alias_approval" not in anchor:
            raise ValueError(f"AI grading requires a two-reviewer anchor approval for {case}")
        prepared.append((result, anchor))
    grades = []
    for result, anchor in prepared:
        review = reviews.get(f'{result["case_id"]}/{result["model"]["provider"]}')
        prediction = result["prediction"] or {}
        automated = evaluator is not None and all(prediction.get(f) for f in ("differential", "testing", "safety"))
        if automated:
            review = evaluator(result, anchor)
        row = grade(result, anchor, review, provisional=automated)
        grades.append(row)
        save_grade(store, run_id, row)
    return grades


def save_grade(store: SQLiteStore, run_id: str, row: dict[str, Any]) -> None:
    with store.connection() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS grades (
                experiment_id TEXT NOT NULL, case_id TEXT NOT NULL, provider TEXT NOT NULL,
                version TEXT NOT NULL, anchor_hash TEXT NOT NULL, review_hash TEXT NOT NULL,
                graded_at TEXT NOT NULL, result TEXT NOT NULL,
                PRIMARY KEY (experiment_id, case_id, provider, version, anchor_hash, review_hash),
                FOREIGN KEY (experiment_id, case_id, provider)
                    REFERENCES interviews (experiment_id, case_id, provider)
            )
        """)
        db.execute("INSERT INTO grades VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING", (
                run_id, row["case_id"], row["provider"], row["version"], row["anchor_sha256"],
                fingerprint((row.get("scorer_revision"), row["review_sha256"])),
                datetime.now(timezone.utc).isoformat(), json.dumps(row),
            ))
