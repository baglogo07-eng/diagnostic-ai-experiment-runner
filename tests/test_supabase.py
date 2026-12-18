import base64
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from unittest.mock import Mock, patch

from diagnostic_ai_lab.cli import main
from diagnostic_ai_lab.supabase import SupabaseError, SupabaseSink, research_record

USER_ID = "6bd31d1e-cb2e-4861-9738-7d31f1f90505"
CLAIMS = base64.urlsafe_b64encode(json.dumps({"role": "authenticated", "sub": USER_ID}).encode())
TOKEN = f"header.{CLAIMS.decode().rstrip('=')}.signature"

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class SupabaseTests(unittest.TestCase):
    def test_local_run_sync_and_resync(self):
        sample = {"experiment_id": "sync", "case_id": "fictional-01",
                  "model": {"provider": "openai"}, "finished_at": "2026-12-01T00:00:00Z"}
        dashboard_key = (USER_ID, "dashboard.settings", research_record(USER_ID, sample)["record_id"])
        dashboard = {"payload": {"theme": "dark"}, "updated_at": "2026-12-01T00:00:00Z"}
        remote = {dashboard_key: deepcopy(dashboard)}

        def post(request, *, timeout):
            url = urlsplit(request.full_url)
            self.assertEqual(url.path, "/rest/v1/research_records")
            self.assertEqual(parse_qs(url.query)["on_conflict"], ["user_id,record_type,record_id"])
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.get_header("Apikey"), "fixture")
            self.assertEqual(request.get_header("Authorization"), f"Bearer {TOKEN}")
            self.assertIn("resolution=ignore-duplicates", request.get_header("Prefer"))
            self.assertEqual(timeout, 30)
            inserted = []
            for row in json.loads(request.data):
                self.assertEqual(row["user_id"], USER_ID)
                self.assertEqual(row["record_type"], "diagnostic_ai_lab.interview.v1")
                self.assertRegex(row["record_id"], r"^diagnostic-ai-lab:interview:v1:[0-9a-f]{64}$")
                self.assertEqual(row["updated_at"], row["payload"]["finished_at"])
                identity = (row["user_id"], row["record_type"], row["record_id"])
                if identity not in remote:
                    remote[identity] = row
                    inserted.append({"record_id": row["record_id"]})
            return io.BytesIO(json.dumps(inserted).encode())

        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "SUPABASE_URL": "https://fixture.supabase.co",
            "SUPABASE_KEY": "fixture",
            "SUPABASE_ACCESS_TOKEN": TOKEN,
        }), patch("diagnostic_ai_lab.supabase.build_opener") as opener:
            opener.return_value.open.side_effect = post
            args = ["--db", str(Path(directory) / "test.sqlite3"), "--experiment-id", "sync"]

            def invoke(command, *extra):
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(main([command, *args, *extra]), 0)
                return json.loads(output.getvalue())

            self.assertEqual(invoke("run", "--cases", str(EXAMPLES / "fictional_cases.json"))["completed"], 6)
            opener.assert_not_called()
            self.assertEqual(invoke("sync-supabase"), {"inserted": 6, "already_present": 0})
            self.assertEqual(invoke("sync-supabase"), {"inserted": 0, "already_present": 6})
            self.assertEqual(len(remote), 7)
            self.assertEqual(remote[dashboard_key], dashboard)
            exported = invoke("export")
            payloads = [row["payload"] for key, row in remote.items() if key != dashboard_key]
            self.assertCountEqual(payloads, exported)
            self.assertTrue(all(row["transcript"] and row["prediction"] for row in payloads))
            self.assertNotIn("hyperthyroidism", json.dumps(payloads))

    def test_failed_response_hides_server_body(self):
        sink = SupabaseSink("https://fixture.supabase.co", "fixture", TOKEN)
        sink._opener = Mock()
        sink._opener.open.side_effect = HTTPError("url", 403, "", {}, io.BytesIO(b"sensitive"))
        with self.assertRaisesRegex(SupabaseError, r"^Supabase returned HTTP 403\.") as failure:
            sink.sync([{"experiment_id": "x", "case_id": "y", "model": {"provider": "z"},
                        "finished_at": "2026-12-01T00:00:00Z"}])
        self.assertNotIn("sensitive", str(failure.exception))
        request = sink._opener.open.call_args.args[0]
        self.assertEqual(request.get_header("Authorization"), f"Bearer {TOKEN}")

    def test_rejects_insecure_url_and_invalid_user_token(self):
        with self.assertRaises(ValueError):
            SupabaseSink("http://fixture.supabase.co", "key", TOKEN)
        with self.assertRaises(ValueError):
            SupabaseSink("https://fixture.supabase.co", "key", "invalid")

    def test_connection_check_is_get_only_and_reports_visibility(self):
        for visible in (False, True):
            with self.subTest(visible=visible), patch.dict(os.environ, {
                "SUPABASE_URL": "https://fixture.supabase.co",
                "SUPABASE_KEY": "fixture",
                "SUPABASE_ACCESS_TOKEN": TOKEN,
            }), patch("diagnostic_ai_lab.supabase.build_opener") as opener:
                rows = [{"user_id": USER_ID, "record_type": "dashboard", "record_id": "private"}] if visible else []
                opener.return_value.open.side_effect = [
                    io.BytesIO(json.dumps({"id": USER_ID}).encode()),
                    io.BytesIO(json.dumps(rows).encode()),
                ]
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(main(["check-supabase"]), 0)
                self.assertEqual(json.loads(output.getvalue()), {
                    "authenticated": True, "table_read_succeeded": True, "owned_row_visible": visible,
                })
                first, second = [call.args[0] for call in opener.return_value.open.call_args_list]
                self.assertEqual(urlsplit(first.full_url).path, "/auth/v1/user")
                self.assertEqual(urlsplit(second.full_url).path, "/rest/v1/research_records")
                self.assertEqual(parse_qs(urlsplit(second.full_url).query), {
                    "select": ["user_id,record_type,record_id"], "user_id": [f"eq.{USER_ID}"], "limit": ["1"],
                })
                for request in (first, second):
                    self.assertEqual(request.method, "GET")
                    self.assertIsNone(request.data)
                    self.assertIsNone(request.get_header("Prefer"))
                    self.assertEqual(request.get_header("Authorization"), f"Bearer {TOKEN}")

    def test_connection_check_distinguishes_authentication_and_read_failure(self):
        for status, stage in ((401, "authentication"), (403, "table read")):
            with self.subTest(stage=stage):
                sink = SupabaseSink("https://fixture.supabase.co", "fixture", TOKEN)
                sink._opener = Mock()
                denied = HTTPError("url", status, "", {}, io.BytesIO(b"sensitive"))
                responses = [io.BytesIO(json.dumps({"id": USER_ID}).encode())] if status == 403 else []
                sink._opener.open.side_effect = [*responses, denied]
                with self.assertRaisesRegex(SupabaseError, f"{stage} failed") as failure:
                    sink.check_connection()
                self.assertNotIn("sensitive", str(failure.exception))
                self.assertEqual(sink._opener.open.call_count, len(responses) + 1)
