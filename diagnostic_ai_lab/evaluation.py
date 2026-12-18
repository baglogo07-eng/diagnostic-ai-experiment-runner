"""Offline diagnosis scoring with explicit accepted labels."""
from collections import defaultdict
from pathlib import Path
from typing import Any

from .cases import normalized, read_json, required_text


def load_key(path: Path) -> dict[str, set[str]]:
    rows = read_json(path)
    if not isinstance(rows, dict) or not rows:
        raise ValueError("Answer key must map case IDs to accepted diagnoses")
    key = {}
    for case_id, labels in rows.items():
        if not isinstance(labels, list) or not labels:
            raise ValueError(f"Expected a nonempty list of accepted labels for {case_id}")
        key[required_text(case_id)] = {normalized(required_text(label)) for label in labels}
    return key


def evaluate(results: list[dict[str, Any]], key: dict[str, set[str]]) -> dict[str, Any]:
    if not results:
        raise ValueError("No completed interviews to score")
    missing = sorted({row["case_id"] for row in results} - key.keys())
    if missing:
        raise ValueError("Missing answer keys for " + ", ".join(missing))
    groups = defaultdict(list)
    scores = []
    for row in results:
        prediction = row["prediction"]
        found = prediction is not None
        score = {
            "case_id": row["case_id"],
            "provider": row["model"]["provider"],
            "complexity": row["complexity"],
            "diagnosis": prediction["diagnosis"] if found else None,
            "correct": found and normalized(prediction["diagnosis"]) in key[row["case_id"]],
            "turns": row["turns"],
        }
        scores.append(score)
        groups[(score["provider"], "all")].append(score)
        groups[(score["provider"], score["complexity"])].append(score)
    summary = []
    for (provider, complexity), rows in sorted(groups.items()):
        n = len(rows)
        correct = sum(row["correct"] for row in rows)
        summary.append({
            "provider": provider, "complexity": complexity, "interviews": n,
            "correct": correct, "accuracy": correct / n,
            "mean_turns": sum(row["turns"] for row in rows) / n,
            "no_diagnosis": sum(row["diagnosis"] is None for row in rows),
        })
    return {"scoring_rule": "exact-label-v1", "summary": summary, "scores": scores}
