"""Import patient-facing facts and resolve approved topic requests."""
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

UNSUPPORTED = "I don't have that information."
_PROTECTED = re.compile(
    r"\b(?:answer keys?|(?:reference|hidden|correct|gold|final|target|ground truth) "
    r"diagnos(?:is|es)|ground truth)\b"
)
MatchStatus = Literal["available", "not_yet_available", "unknown", "ambiguous", "protected"]


def normalized(text: str) -> str:
    """Normalize evaluation labels without changing the scoring rule."""
    return " ".join(text.casefold().split())


def topic_key(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.findall(r"[^\W_]+", text.replace("'", "").replace("’", "")))


def protected(key: str) -> bool:
    return key in {"diagnosis", "diagnoses"} or bool(_PROTECTED.search(key))


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def required_text(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty string")
    return value.strip()


@dataclass(frozen=True)
class PatientFact:
    response: str
    available_from_turn: int = 1


@dataclass(frozen=True)
class FactMatch:
    requested_topic: str
    canonical_topic: str | None
    response: str
    available: bool
    status: MatchStatus


@dataclass(frozen=True)
class Case:
    case_id: str
    complexity: str
    opening: str
    topics: dict[str, PatientFact]
    aliases: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def match(self, request: str, turn: int = 1) -> FactMatch:
        if turn < 1:
            raise ValueError("Interview turn must be positive")
        key = topic_key(request)
        if protected(key):
            return FactMatch(request, None, UNSUPPORTED, False, "protected")
        canonical = next((label for label in self.topics if topic_key(label) == key), None)
        if canonical is None:
            matches = self.aliases.get(key, ())
            if len(matches) != 1:
                status = "ambiguous" if matches else "unknown"
                return FactMatch(request, None, UNSUPPORTED, False, status)
            canonical, = matches
        fact = self.topics[canonical]
        if turn < fact.available_from_turn:
            return FactMatch(request, canonical, UNSUPPORTED, False, "not_yet_available")
        return FactMatch(request, canonical, fact.response, True, "available")

    def answer(self, topic: str, turn: int = 1) -> str:
        return self.match(topic, turn).response


def parse_fact(value: object) -> PatientFact:
    if isinstance(value, str):
        required_text(value)
        return PatientFact(value)
    if not isinstance(value, dict) or not {"response"} <= value.keys() <= {"response", "available_from_turn"}:
        raise ValueError("Topic facts must be strings or objects with response and optional available_from_turn")
    response = value["response"]
    required_text(response)
    turn = value.get("available_from_turn", 1)
    if type(turn) is not int or turn < 1:
        raise ValueError("available_from_turn must be a positive integer")
    return PatientFact(response, turn)


def parse_topics(raw: object) -> dict[str, PatientFact]:
    if not isinstance(raw, dict):
        raise ValueError("Topics must be a JSON object")
    topics = {}
    keys = set()
    for label, value in raw.items():
        label = required_text(label)
        key = topic_key(label)
        if not key or key in keys or protected(key):
            raise ValueError("Canonical topics must be distinct, nonempty patient-facing labels")
        topics[label] = parse_fact(value)
        keys.add(key)
    return topics


def parse_aliases(raw: object, topics: dict[str, PatientFact]) -> dict[str, tuple[str, ...]]:
    if not isinstance(raw, dict):
        raise ValueError("topic_aliases must map canonical labels to arrays of approved phrases")
    canonical_labels = {topic_key(label): label for label in topics}
    aliases: dict[str, set[str]] = {}
    for label, entries in raw.items():
        canonical = canonical_labels.get(topic_key(required_text(label)))
        if canonical is None or not isinstance(entries, list):
            raise ValueError("Aliases must target a declared canonical topic and use an array")
        for entry in entries:
            key = topic_key(required_text(entry))
            if not key or protected(key):
                raise ValueError("Topic aliases must be nonempty patient-facing phrases")
            if key in canonical_labels and canonical_labels[key] != canonical:
                raise ValueError("A topic alias cannot shadow another canonical topic")
            aliases.setdefault(key, set()).add(canonical)
    return {key: tuple(sorted(matches)) for key, matches in aliases.items()}


def load_cases(path: Path) -> list[Case]:
    """Import patient-facing data with a strict field allowlist."""
    rows = read_json(path)
    if not isinstance(rows, list) or not rows:
        raise ValueError("Cases must be a nonempty JSON array")
    cases = []
    seen = set()
    required = {"case_id", "complexity", "opening", "topics"}
    for row in rows:
        if not isinstance(row, dict) or not required <= row.keys() <= required | {"topic_aliases"}:
            raise ValueError("Each case must contain case_id, complexity, opening and topics only, plus optional topic_aliases")
        case_id = required_text(row["case_id"])
        complexity = required_text(row["complexity"])
        if case_id in seen or complexity not in {"less", "more"}:
            raise ValueError(f"Duplicate case ID or invalid complexity for {case_id}")
        topics = parse_topics(row["topics"])
        aliases = parse_aliases(row.get("topic_aliases", {}), topics)
        cases.append(Case(case_id, complexity, required_text(row["opening"]), topics, aliases))
        seen.add(case_id)
    return cases
