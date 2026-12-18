import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock

from diagnostic_ai_lab.cases import load_cases
from diagnostic_ai_lab.cli import main
from diagnostic_ai_lab.experiment import run_experiment
from diagnostic_ai_lab.grading import REVIEW_ITEMS, VERSION, grade, grade_run
from diagnostic_ai_lab.monitor import saved_interviews
from diagnostic_ai_lab.providers import Model, ProviderError, Reply
from diagnostic_ai_lab.storage import SQLiteStore

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ResearchTests(unittest.TestCase):
    def anchor(self):
        return {
            "diagnosis": {"exact": ["migraine"], "entity": ["migraine syndrome"], "syndrome": ["headache"]},
            "history": ["onset", "previous", "location", "severity", "triggers"],
            "review": {item: "Fictional clinical evidence" for items in REVIEW_ITEMS.values() for item in items},
        }

    def test_rounds_review_snapshots_and_monitor(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            db = Path(directory) / "test.sqlite3"
            args = ["run", "--research", "--experiment-id", "fixture", "--repeat", "2", "--db", str(db),
                    "--cases", str(EXAMPLES / "fictional_cases.json"), "--case", "fictional-01"]
            self.assertEqual(main(args), 0)
            self.assertEqual(main(args), 0)
            store = SQLiteStore(db)
            anchor = self.anchor()
            anchors = Path(directory) / "anchors.json"
            anchors.write_text(json.dumps({"version": VERSION, "cases": {"fictional-01": anchor}}))
            for round_id in ("fixture-r001", "fixture-r002"):
                rows = store.results(round_id)
                self.assertEqual(len(rows), 3)
                self.assertTrue(all(row["prediction"]["safety"] for row in rows))
                initial = grade_run(store, round_id, anchors, None)
                self.assertTrue(all(row["total"] is None for row in initial))
                self.assertEqual(initial[0]["categories"], {"diagnosis": 40, "history": 3})
                review = {
                    "reviewer": "synthetic-reviewer",
                    "transcript_sha256": initial[0]["transcript_sha256"],
                    "anchor_sha256": initial[0]["anchor_sha256"],
                    "items": {item: {"met": item != "safety", "transcript_entries": [4]}
                              for item in anchor["review"]},
                }
                with self.assertRaisesRegex(ValueError, "matching"):
                    grade(rows[0], anchor, {**review, "anchor_sha256": "wrong"})
                review_path = Path(directory) / "review.json"
                review_path.write_text(json.dumps({f'fictional-01/{initial[0]["provider"]}': review}))
                for _ in range(2):
                    complete = grade_run(store, round_id, anchors, review_path)
                    self.assertEqual(complete[0]["total"], 83)
                saved = saved_interviews(db, round_id)
                self.assertEqual(len(saved[0]["grades"]), 2)
                self.assertEqual(saved[0]["grades"][-1]["total"], 83)
                self.assertNotIn("synthetic-reviewer", json.dumps(saved))
            with self.assertLogs(level="ERROR"):
                self.assertEqual(main(["sync-supabase", "--db", str(db), "--experiment-id", "fixture-r001"]), 1)

    def test_calibration_tiers_and_missing_final(self):
        anchor = self.anchor()
        bare = {"case_id": "fictional-01", "model": {"provider": "mock"}, "transcript": []}
        for label, points in [(" MIGRAINE ", 40), ("migraine syndrome", 30), ("headache", 20),
                              ("unknown", None), (None, 0)]:
            with self.subTest(label=label):
                prediction = {"diagnosis": label} if label else None
                scored = grade({**bare, "prediction": prediction}, anchor)
                self.assertEqual(scored["categories"]["diagnosis"], points)
                self.assertEqual(scored["status"], "unassessable")
                self.assertIsNone(scored["total"])

    def test_version_drift_is_saved_as_technical_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "test.sqlite3")
            case = load_cases(EXAMPLES / "fictional_cases.json")[0]
            provider = Mock(model=Model("openai", "fixed"))
            provider.complete.return_value = Reply('{"action":"ask","topic":"onset"}', "different")
            with self.assertLogs(level="ERROR"):
                counts = run_experiment("drift", [case], [provider], 4, store, False, research=True,
                                        expected_versions={"openai": "fixed"})
            self.assertEqual(counts["failed"], 1)
            self.assertEqual(store.results("drift"), [])
            provider.complete.assert_called_once()
            with store.connection() as db:
                partial = json.loads(db.execute("SELECT result FROM interview_failures").fetchone()[0])
            self.assertEqual(partial["transcript"][-1]["reply"]["reported_model"], "different")

    def test_failure_persists_partial_transcript(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SQLiteStore(Path(directory) / "test.sqlite3")
            case = load_cases(EXAMPLES / "fictional_cases.json")[0]
            provider = Mock(model=Model("openai", "fixed"))
            provider.complete.side_effect = ProviderError("HTTP 503")
            with self.assertLogs(level="ERROR"):
                result = run_experiment("failure", [case], [provider], 4, store, False, research=True)
            self.assertEqual(result["failed"], 1)
            self.assertEqual(store.results("failure"), [])
            with store.connection() as db:
                error, result = db.execute("SELECT error, result FROM interview_failures").fetchone()
            partial = json.loads(result)
            self.assertEqual(error, "HTTP 503")
            self.assertEqual(partial["status"], "technical_failure")
            self.assertEqual(partial["transcript"][1]["message"]["role"], "user")
