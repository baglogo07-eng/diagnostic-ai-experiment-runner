"""CLI for separate interview, export and evaluation stages."""
import argparse
import json
import logging
import sqlite3
from pathlib import Path
from typing import Sequence

from .cases import load_cases
from .evaluation import evaluate, load_key
from .experiment import run_experiment
from .progress import journal
from .providers import ProviderError, configured_providers
from .storage import SQLiteStore
from .supabase import SupabaseError, SupabaseSink


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Run or resume interviews, using mocks by default")
    run.add_argument("--cases", type=Path, required=True)
    run.add_argument("--max-turns", type=int, default=8)
    run.add_argument("--mock-delay", type=float, default=0, help="Pause before each mock reply (seconds)")
    run.add_argument("--research", action="store_true", help="Use the structured research interview protocol")
    run.add_argument("--case", action="append", help="Include only this opaque case ID (repeatable)")
    run.add_argument("--repeat", type=int, default=1, help="Independent runs with distinct round IDs")
    run.add_argument("--expect-model", action="append", default=[], metavar="PROVIDER=REVISION")
    run.add_argument("--live", action="store_true", help="Send requests to real provider APIs")
    score = commands.add_parser("evaluate", help="Score stored interviews offline")
    score.add_argument("--key", type=Path, required=True)
    grading = commands.add_parser("grade-research", help="Grade saved interviews offline")
    grading.add_argument("--anchors", type=Path, required=True)
    grading.add_argument("--reviews", type=Path)
    grading.add_argument("--approved-aliases", type=Path, help="Clinically reviewed aliases and anchor approvals")
    grading.add_argument("--ai-evaluator", action="store_true", help="Explicitly call the configured evaluator API")
    commands.add_parser("export", help="Print saved interviews and transcripts as JSON")
    commands.add_parser("sync-supabase", help="Copy stored results to a configured Supabase table")
    cloud = commands.add_parser("sync-research", help="Preview or upload approved completed research results")
    cloud.add_argument("--approved-export-sha256", help="Upload only the reviewed payload with this digest")
    for command in commands.choices.values():
        command.add_argument("--experiment-id", required=True)
        command.add_argument("--db", type=Path, default=Path("data/lab.sqlite3"))
    commands.add_parser("check-supabase", help="Verify Supabase authentication and table access using GET only")
    commands.add_parser("check-research-sync", help="Verify research sync access without uploading")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        if args.command == "check-research-sync":
            from .research_sync import ResearchSink
            print(json.dumps(ResearchSink.from_environment().verify(), indent=2))
            return 0
        if args.command == "check-supabase":
            print(json.dumps(SupabaseSink.from_environment().check_connection(), indent=2))
            return 0
        if args.command == "run":
            cases = load_cases(args.cases)
            if args.case:
                chosen = set(args.case)
                cases = [case for case in cases if case.case_id in chosen]
                if {case.case_id for case in cases} != chosen:
                    raise ValueError("One or more requested case IDs are missing")
            if args.repeat < 1:
                raise ValueError("Repetition count must be positive")
            providers = configured_providers(args.live, args.mock_delay)
            versions = dict(item.split("=", 1) for item in args.expect_model)
            if args.research and args.live:
                if set(versions) != {p.model.provider for p in providers} or not all(versions.values()):
                    raise ValueError("Live research requires one expected reported revision per provider")
            store = SQLiteStore(args.db)
            outputs = {}
            for round_index in range(args.repeat):
                run_id = (args.experiment_id if args.repeat == 1
                          else f"{args.experiment_id}-r{round_index + 1:03d}")
                offset = round_index % len(providers)
                ordered = providers[offset:] + providers[:offset]
                with journal(args.db):
                    outputs[run_id] = run_experiment(
                        run_id, cases, ordered, args.max_turns, store, args.live,
                        research=args.research, expected_versions=versions,
                    )
            print(json.dumps(next(iter(outputs.values())) if args.repeat == 1 else outputs, indent=2))
            return int(any(row["failed"] for row in outputs.values()))
        if not args.db.is_file():
            raise ValueError("Database does not exist")
        store = SQLiteStore(args.db)
        if args.command == "grade-research":
            from .grading import grade_run
            evaluator = None
            if args.ai_evaluator:
                from .ai_grader import AIGrader
                evaluator = AIGrader.from_environment()
            output = grade_run(store, args.experiment_id, args.anchors, args.reviews,
                               aliases_path=args.approved_aliases, evaluator=evaluator)
            print(json.dumps(output, indent=2))
            return 0
        if args.command == "sync-research":
            from .research_sync import ResearchSink, package_export
            if args.approved_export_sha256:
                output = ResearchSink.from_environment().upload(store, args.experiment_id, args.approved_export_sha256)
            else:
                output = package_export(store, args.experiment_id)
            print(json.dumps(output, indent=2))
            return 0
        results = store.results(args.experiment_id)
        if args.command == "evaluate":
            output = evaluate(results, load_key(args.key))
        elif args.command == "sync-supabase":
            if store.manifest(args.experiment_id).get("protocol_version", 0) >= 3:
                raise ValueError("Research-protocol runs are local only")
            output = SupabaseSink.from_environment().sync(results)
        else:
            output = results
        print(json.dumps(output, indent=2))
        return 0
    except (OSError, ValueError, sqlite3.Error, SupabaseError, ProviderError) as error:
        logging.error("%s", error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
