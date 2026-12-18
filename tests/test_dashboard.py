import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from diagnostic_ai_lab.dashboard_data import summarize_usage
from diagnostic_ai_lab.monitor import make_server
from diagnostic_ai_lab.storage import SQLiteStore


def result(provider, model, usage):
    return {
        "case_id": "case", "experiment_id": "test", "model": {"provider": provider, "model": model},
        "started_at": "2026-12-07T00:00:00Z", "prediction": {"diagnosis": "example"},
        "transcript": [{"message": {"role": "assistant", "content": "example"},
                        "reply": {"reported_model": model, "usage": usage}}],
    }


class DashboardTests(unittest.TestCase):
    def test_pilot_usage_normalization_and_costs(self):
        inputs = [
            ("openai", "gpt-6.2-sol", {"prompt_tokens": 4080, "completion_tokens": 412},
             4080, 412, "0.01228000"),
            ("anthropic", "claude-sonnet-4-6", {"input_tokens": 4127, "output_tokens": 519},
             4127, 519, "0.02016600"),
            ("gemini", "gemini-3.8-flash",
             {"promptTokenCount": 1861, "candidatesTokenCount": 424, "thoughtsTokenCount": 495},
             1861, 919, "0.00484200"),
        ]
        for provider, model, usage, expected_in, expected_out, expected_usd in inputs:
            with self.subTest(provider=provider):
                summary = summarize_usage(result(provider, model, usage))
                self.assertEqual((summary["input_tokens"], summary["output_tokens"], summary["estimated_usd"]),
                                 (expected_in, expected_out, expected_usd))
                self.assertFalse(summary["cost_incomplete"])
        row = result("openai", "gpt-6.2-sol", {"prompt_tokens": 30, "completion_tokens": 20})
        row["transcript"].append({"reply": { "usage": None}})
        self.assertTrue(summarize_usage(row)["cost_incomplete"])
        row["started_at"] = "2027-01-01T00:00:00Z"
        self.assertIsNone(summarize_usage(row)["estimated_usd"])
        self.assertIsNone(summarize_usage(result("openai", "mock", {}))["input_tokens"])

    def test_dashboard_loopback_projection_and_read_only_routes(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.sqlite3"
            store = SQLiteStore(db_path)
            store.register("test", {})
            row = result("openai", "gpt-6.2-sol", {"prompt_tokens": 4080, "completion_tokens": 412})
            with store.connection() as db:
                db.execute("INSERT INTO interviews VALUES (?, ?, ?, ?)", ("test", "case", "openai", json.dumps(row)))
            before = db_path.read_bytes()
            with make_server(db_path, 0, dashboard=True) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                url = f"http://127.0.0.1:{server.server_port}"
                try:
                    with urlopen(url, timeout=3) as response:
                        html = response.read()
                        self.assertIn(b"Runner Results", html)
                        self.assertNotIn(b"jsdelivr", html)
                        self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
                    with urlopen(url + "/api/dashboard", timeout=3) as response:
                        payload = json.load(response)
                        self.assertEqual(response.headers["Cache-Control"], "no-store")
                    self.assertEqual(payload["experiments"], ["test"])
                    self.assertEqual(payload["interviews"][0]["dashboard_usage"]["estimated_usd"], "0.01228000")
                    with urlopen(url + "/monitor", timeout=3) as response:
                        self.assertIn(b"Interview monitor", response.read())
                    for request, status in [
                        (Request(url + "/api/dashboard", data=b"x"), 501),
                        (Request(url + "/api/dashboard", headers={"Sec-Fetch-Site": "cross-site"}), 403),
                        (Request(url + "/api/dashboard?experiment=unknown"), 404),
                    ]:
                        with self.assertRaises(HTTPError) as failure:
                            urlopen(request, timeout=3)
                        self.assertEqual(failure.exception.code, status)
                finally:
                    server.shutdown()
                    thread.join()
            self.assertEqual(db_path.read_bytes(), before)
