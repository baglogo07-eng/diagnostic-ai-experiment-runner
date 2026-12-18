import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

from diagnostic_ai_lab.ai_grader import AIGrader
from diagnostic_ai_lab.approved_aliases import apply_approval
from diagnostic_ai_lab.grading import REVIEW_ITEMS, VERSION, fingerprint, grade, grade_run, save_grade
from diagnostic_ai_lab.monitor import saved_interviews
from diagnostic_ai_lab.providers import Model, Reply
from diagnostic_ai_lab.research_sync import CHECKS, CONTRACT, ResearchSink, package_export
from diagnostic_ai_lab.storage import SQLiteStore
from diagnostic_ai_lab.supabase import SupabaseError
from tests.test_supabase import TOKEN, USER_ID


def fixture():
    items = {i: "Approved item" for group in REVIEW_ITEMS.values() for i in group}
    anchor = {"diagnosis": {"exact": ["Calcific tendinosis"], "entity": [], "syndrome": []},
              "history": ["onset", "previous", "location", "severity", "triggers"], "review": items,
              "source_id": "PMC1234", "raw_case": "NEVER_EXPORT_RAW_CASE"}
    row = {"experiment_id": "run", "case_id": "fixture", "status": "final", "complexity": "less",
           "model": {"provider": "openai", "model": "gpt-6.2-sol", "api_key": "NEVER_EXPORT_KEY"},
           "started_at": "2026-12-07T00:00:00Z", "finished_at": "2026-12-07T00:00:01Z", "turns": 1,
           "prediction": {"diagnosis": "Calcific tendinopathy", "reasoning": "Evidence",
                          "differential": "Alternative", "testing": "Test", "safety": "Follow-up"},
           "transcript": [{"timestamp": "t0", "message": {"role": "system", "content": "Protocol"}},
                          {"timestamp": "t1", "message": {"role": "assistant", "content": "A clear test result"},
                           "reply": {"reported_model": "gpt-6.2-sol", "usage": {
                               "prompt_tokens": 100, "completion_tokens": 20, "private": "NEVER_EXPORT_KEY"
                           }}}],
           "private_answer_key": "NEVER_EXPORT_ANSWER", "simulator_facts": "NEVER_EXPORT_FACTS"}
    approval = {"anchor_sha256": fingerprint(anchor), "reviewers": ["Review A", "Review B"],
                "aliases": {"exact": ["calcific tendinopathy"]}}
    return row, anchor, approval


class ResearchUpdateTests(unittest.TestCase):
    def test_approved_alias_changes_unknown_to_credit_and_rejects_unsafe_approval(self):
        row, anchor, approval = fixture()
        old = grade(row, anchor)
        self.assertIsNone(old["categories"]["diagnosis"])
        self.assertEqual(old["diagnosis_status"], "unresolved")
        effective = apply_approval(anchor, approval, fingerprint(anchor))
        self.assertEqual(grade(row, effective)["categories"]["diagnosis"], 40)
        self.assertEqual(anchor["diagnosis"]["exact"], ["Calcific tendinosis"])
        for modified in [{"reviewers": ["Review A", "review a"]}, {"anchor_sha256": "wrong"},
                         {"aliases": {"syndrome": ["Calcific tendinosis"]}}]:
            with self.assertRaises(ValueError):
                apply_approval(anchor, {**approval, **modified}, fingerprint(anchor))

    def test_evaluator_validates_exact_citations_and_preserves_provisional_status(self):
        row, anchor, approval = fixture()
        effective = apply_approval(anchor, approval, fingerprint(anchor))
        model = Mock(model=Model("anthropic", "grader"))
        items = {n: {"met": True, "confidence": .8, "citations": [{"entry": 1, "quote": "clear test"}]}
                 for n in effective["review"]}
        model.complete.return_value = Reply(json.dumps(items), "grader", "request", {"input_tokens": 3})
        grader = AIGrader(model, "grader")
        review = grader(row, effective)
        grade_result = grade(row, effective, review, provisional=True)
        self.assertEqual((grade_result["status"], grade_result["total"], grade_result["confidence"]),
                         ("provisional", 85, .8))
        self.assertEqual(grade_result["version"], VERSION)
        self.assertEqual(grade_result["review_items"]["selection"]["citations"][0]["quote"], "clear test")
        prompt = model.complete.call_args.args[1][0].content
        self.assertIn("calcific tendinopathy", prompt)
        self.assertNotIn("NEVER_EXPORT", prompt)
        items["selection"]["citations"][0]["quote"] = "invented quote"
        model.complete.return_value = Reply(json.dumps(items), "grader")
        with self.assertRaisesRegex(ValueError, "not in the transcript"):
            grader(row, effective)

    def test_grade_run_requires_approval_before_any_evaluator_request(self):
        row, anchor, approval = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = SQLiteStore(root / "test.sqlite3")
            store.register("run", {"protocol_version": 3})
            with store.connection() as db:
                db.execute("INSERT INTO interviews VALUES (?, ?, ?, ?)", ("run", "fixture", "openai", json.dumps(row)))
            anchor_file = root / "anchors.json"
            anchor_file.write_text(json.dumps({"version": VERSION, "cases": {"fixture": anchor}}))
            approval_file = root / "approved.json"
            approval_file.write_text(json.dumps({"version": VERSION, "cases": {"fixture": approval}}))
            provider = Mock(model=Model("anthropic", "grader"))
            provider.complete.return_value = Reply(json.dumps({
                name: {"met": False, "confidence": 0.5, "citations": [{"entry": 1, "quote": "clear test"}]}
                for name in anchor["review"]
            }), "grader")
            with self.assertRaisesRegex(ValueError, "two-reviewer"):
                grade_run(store, "run", anchor_file, None, evaluator=AIGrader(provider, "grader"))
            provider.complete.assert_not_called()
            result = grade_run(store, "run", anchor_file, None, aliases_path=approval_file,
                               evaluator=AIGrader(provider, "grader"))[0]
            self.assertEqual((result["status"], result["total"]), ("provisional", 40))
            self.assertEqual(saved_interviews(store.path, "run")[0]["grades"][0]["evaluator_model"], "grader")

    def test_sync_verification_redaction_idempotence_and_local_receipts(self):
        row, anchor, _ = fixture()
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteStore(Path(tmp) / "lab.sqlite3")
            store.register("run", {"protocol_version": 3})
            with store.connection() as db:
                db.execute("INSERT INTO interviews VALUES (?, ?, ?, ?)", ("run", "fixture", "openai", json.dumps(row)))
            save_grade(store, "run", grade(row, anchor))
            export = package_export(store, "run")
            self.assertEqual(len(export["records"]), 2)
            self.assertNotIn("NEVER_EXPORT", json.dumps(export))
            self.assertNotIn("Calcific tendinosis", json.dumps(export))
            self.assertIn("A clear test result", json.dumps(export))

            sink = ResearchSink("https://fixture.supabase.co", "sb_publishable_fixture", TOKEN)
            sink._opener = Mock()
            remote = {}
            state = {"ready": False, "other": False}
            def http(request, *, timeout):
                parsed = urlsplit(request.full_url)
                q = parse_qs(parsed.query)
                if parsed.path == "/auth/v1/user":
                    payload = {"id": USER_ID}
                elif parsed.path.endswith("/rpc/diagnostic_lab_sync_readiness"):
                    payload = {"contract": CONTRACT, **dict.fromkeys(CHECKS, state["ready"])}
                else:
                    self.assertEqual(parsed.path, "/rest/v1/diagnostic_lab_results")
                    self.assertEqual(request.get_header("Authorization"), f"Bearer {TOKEN}")
                    if request.get_method() == "POST":
                        self.assertEqual(q["on_conflict"], ["user_id,record_id"])
                        self.assertIn("resolution=ignore-duplicates", request.headers["Prefer"])
                        payload = []
                        for record in json.loads(request.data):
                            self.assertEqual(record["user_id"], USER_ID)
                            self.assertNotIn("NEVER_EXPORT", json.dumps(record))
                            if record["record_id"] not in remote:
                                remote[record["record_id"]] = record
                                payload.append({"record_id": record["record_id"]})
                    elif q.get("user_id") == [f"neq.{USER_ID}"]:
                        payload = [{"record_id": "other"}] if state["other"] else []
                    elif "record_id" in q:
                        payload = list(remote.values())
                    else:
                        payload = []
                return io.BytesIO(json.dumps(payload).encode())

            sink._opener.open.side_effect = http
            with self.assertRaisesRegex(ValueError, "exact SHA"):
                sink.upload(store, "run", "wrong")
            sink._opener.open.assert_not_called()
            with self.assertRaisesRegex(SupabaseError, "access checks failed"):
                sink.upload(store, "run", export["export_sha256"])
            state.update(ready=True, other=True)
            with self.assertRaisesRegex(SupabaseError, "another owner"):
                sink.upload(store, "run", export["export_sha256"])
            self.assertTrue(all(c.args[0].get_method() == "GET" for c in sink._opener.open.call_args_list))
            state["other"] = False
            self.assertEqual(sink.upload(store, "run", export["export_sha256"]),
                             {"inserted": 2, "already_present": 0, "verified": 2})
            self.assertEqual(sink.upload(store, "run", export["export_sha256"]),
                             {"inserted": 0, "already_present": 2, "verified": 2})
            self.assertEqual(saved_interviews(store.path, "run")[0]["sync_receipts"], {"interview": 1, "grade": 1})
            remote[export["records"][0]["record_id"]]["payload"] = {}
            with self.assertRaisesRegex(SupabaseError, "approved payload fingerprints"):
                sink.upload(store, "run", export["export_sha256"])
