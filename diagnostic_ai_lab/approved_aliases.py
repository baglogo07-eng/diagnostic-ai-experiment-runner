"""Offline clinical alias approvals tied to a specific case anchor revision."""
from typing import Any

from .cases import normalized, required_text


def apply_approval(anchor: dict[str, Any], approval: dict[str, Any], anchor_hash: str) -> dict[str, Any]:
    if set(approval) != {"anchor_sha256", "reviewers", "aliases"} or approval["anchor_sha256"] != anchor_hash:
        raise ValueError("Alias approval must match the source anchor hash")
    reviewers = approval["reviewers"]
    if not isinstance(reviewers, list) or len({normalized(required_text(name)) for name in reviewers}) < 2:
        raise ValueError("Alias approval requires at least two distinct clinical reviewers")
    aliases = approval["aliases"]
    if not isinstance(aliases, dict) or set(aliases) - set(anchor["diagnosis"]):
        raise ValueError("Approved aliases must be grouped by rubric diagnosis tier")
    effective = {tier: list(labels) for tier, labels in anchor["diagnosis"].items()}
    known = {normalized(label): tier for tier, labels in effective.items() for label in labels}
    for tier, labels in aliases.items():
        if not isinstance(labels, list):
            raise ValueError("Approved alias tiers must contain arrays")
        for raw in labels:
            label = required_text(raw)
            key = normalized(label)
            if key in known and known[key] != tier:
                raise ValueError("An approved alias conflicts with an existing diagnosis tier")
            if key not in known:
                effective[tier].append(label)
                known[key] = tier
    return {**anchor, "diagnosis": effective, "clinical_alias_approval": approval}
