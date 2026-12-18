"""Execute the case-by-provider matrix with resumable persistence."""
import hashlib
import json
import logging
from dataclasses import asdict
from typing import Sequence

from .cases import Case, required_text
from .interview import RESEARCH_SYSTEM, SYSTEM, Interview, InterviewFailed, interview
from .progress import context, emit
from .providers import Provider, ProviderError, RestProvider
from .storage import Store

logger = logging.getLogger(__name__)


def run_experiment(experiment_id: str, cases: Sequence[Case], providers: Sequence[Provider],
                   max_turns: int, store: Store, live: bool, *, research: bool = False,
                   expected_versions: dict[str, str] | None = None) -> dict[str, int]:
    experiment_id = required_text(experiment_id)
    names = [provider.model.provider for provider in providers]
    ids = [case.case_id for case in cases]
    if max_turns < 1 or not cases or not names or len(set(names)) != len(names) or len(set(ids)) != len(ids):
        raise ValueError("Expected distinct cases and providers and a positive turn limit")
    dataset = json.dumps([asdict(case) for case in sorted(cases, key=lambda case: case.case_id)],
                         sort_keys=True).encode()
    with context(experiment_id=experiment_id, max_turns=max_turns):
        emit("run_started")
        try:
            counts = _run(experiment_id, cases, providers, max_turns, store, live, dataset, ids, research, expected_versions or {})
        except Exception:
            emit("run_failed", message="The experiment stopped. See the runner console for details.")
            raise
        emit("run_finished", **counts)
        return counts


def _run(experiment_id: str, cases: Sequence[Case], providers: Sequence[Provider],
         max_turns: int, store: Store, live: bool, dataset: bytes, ids: list[str],
         research: bool, expected_versions: dict[str, str]) -> dict[str, int]:
    first = providers[0]
    transport = first.transport if live and research and isinstance(first, RestProvider) else None
    research_manifest = {
        "expected_versions": expected_versions,
        "case_order": ids,
        "provider_order": [provider.model.provider for provider in providers],
        "timeout": transport.timeout if transport else None,
        "attempts": transport.attempts if transport else None,
    } if research else {}
    store.register(experiment_id, {
        **research_manifest,
        "case_digest": hashlib.sha256(dataset).hexdigest(),
        "case_ids": sorted(ids),
        "models": sorted((asdict(p.model) for p in providers), key=lambda m: m["provider"]),
        "max_turns": max_turns,
        "live": live,
        "protocol_version": 3 if research else 2,
        "system": RESEARCH_SYSTEM if research else SYSTEM,
    })
    counts = {"completed": 0, "skipped": 0, "failed": 0}
    for case in cases:
        for provider in providers:
            with context(case_id=case.case_id, provider=provider.model.provider,
                         model=provider.model.model):
                result: Interview | None = None

                def execute() -> Interview:
                    nonlocal result
                    emit("interview_started")
                    result = interview(experiment_id, case, provider, max_turns, research,
                                       expected_versions.get(provider.model.provider))
                    return result

                try:
                    completed = store.run_once(experiment_id, case.case_id, provider.model.provider, execute)
                except ProviderError as error:
                    if isinstance(error, InterviewFailed):
                        store.record_failure(error.partial, str(error))
                    logger.error("Experiment %s, case %s, provider %s: %s",
                                 experiment_id, case.case_id, provider.model.provider, error)
                    emit("error", message=str(error))
                    counts["failed"] += 1
                else:
                    if completed:
                        emit("interview_saved", status=result.status if result is not None else None)
                        counts["completed"] += 1
                    else:
                        emit("interview_skipped")
                        counts["skipped"] += 1
    return counts
