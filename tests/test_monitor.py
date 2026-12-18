import io
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from diagnostic_ai_lab.cases import load_cases
from diagnostic_ai_lab.experiment import run_experiment
from diagnostic_ai_lab.monitor import make_server, read_events
from diagnostic_ai_lab.progress import context, journal, journal_directory, listen
from diagnostic_ai_lab.providers import Mock as MockProvider
from diagnostic_ai_lab.providers import Model, ProviderError, Transport
from diagnostic_ai_lab.storage import SQLiteStore

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class MonitorTests(unittest.TestCase):
    def test_live_events_are_visible_before_saved_transcript(self):
        case = load_cases(EXAMPLES / "fictional_cases.json")[0]
        model = Model("openai", "mock")
        mock = MockProvider(model)
        waiting = threading.Event()
        resume = threading.Event()
        provider = Mock(model=model)

        def reply(system, messages):
            waiting.set()
            if not resume.wait(5):
                raise AssertionError("Test did not release the mock provider")
            return mock.complete(system, messages)

        provider.complete.side_effect = reply
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.sqlite3"
            store = SQLiteStore(database)
            with make_server(database, 0) as server, ThreadPoolExecutor(2) as pool:
                server_task = pool.submit(server.serve_forever)
                origin = f"http://127.0.0.1:{server.server_port}"

                def fetch(path, **params):
                    with urlopen(f"{origin}{path}?{urlencode(params)}", timeout=3) as response:
                        return json.load(response)

                def run():
                    with journal(database):
                        return run_experiment("demo", [case], [provider], 3, store, live=False)

                try:
                    runner = pool.submit(run)
                    self.assertTrue(waiting.wait(3))
                    run_id = fetch("/api/runs")["runs"][0]["id"]
                    batch = fetch("/api/events", run=run_id)
                    events = batch["events"]
                    self.assertEqual([event["kind"] for event in events],
                                     ["run_started", "interview_started", "opening", "turn"])
                    self.assertEqual(events[-2]["text"], case.opening)
                    self.assertEqual((events[-1]["turn"], events[-1]["max_turns"]), (1, 3))
                    self.assertEqual(fetch("/api/saved"), [])
                    with urlopen(origin, timeout=3) as page:
                        self.assertIn(b"Interview monitor", page.read())
                    with self.assertRaises(HTTPError) as error:
                        urlopen(Request(origin, data=b""), timeout=3)
                    self.assertEqual(error.exception.code, 501)
                    resume.set()
                    self.assertEqual(runner.result(3)["completed"], 1)
                    tail = fetch("/api/events", run=run_id, offset=batch["offset"])
                    details = {event["kind"]: event for event in tail["events"]}
                    self.assertEqual(details["question"]["text"], "onset")
                    self.assertEqual(details["response"]["text"], case.answer("onset"))
                    self.assertEqual(details["response"]["canonical_topic"], "onset")
                    self.assertTrue(details["response"]["available"])
                    self.assertEqual(details["diagnosis"]["diagnosis"], "migraine")
                    self.assertTrue(details["diagnosis"]["rationale"])
                    self.assertEqual(details["run_finished"]["completed"], 1)
                    saved = fetch("/api/saved", experiment="demo")
                    self.assertEqual(saved[0]["prediction"]["diagnosis"], "migraine")
                    self.assertEqual(saved[0]["transcript"][2]["patient_response"], {
                        "delivered": True,
                        "match": {"requested_topic": "onset", "canonical_topic": "onset",
                                  "response": case.answer("onset"), "available": True, "status": "available"},
                    })
                    self.assertEqual(saved[0]["transcript"][3]["message"]["content"].splitlines()[0],
                                     "Patient response: " + json.dumps(case.answer("onset")))
                    self.assertNotIn("fictional_key", json.dumps(events + tail["events"]))
                finally:
                    resume.set()
                    server.shutdown()
                    server_task.result(3)

    def test_retry_event_and_failed_interview(self):
        case = load_cases(EXAMPLES / "fictional_cases.json")[0]
        events = []
        transport = Transport(1, 2)
        transport.opener = Mock()
        transport.opener.open.side_effect = HTTPError("url", 503, "", {}, io.BytesIO(b"private body"))
        with listen(events.append), context(turn=2), patch("diagnostic_ai_lab.providers.time.sleep"):
            with self.assertLogs("diagnostic_ai_lab.providers", "WARNING"):
                with self.assertRaises(ProviderError):
                    transport.post("mock", "https://example.com", {}, {})
        self.assertEqual((events[0]["kind"], events[0]["turn"], events[0]["next_attempt"]),
                         ("retry", 2, 2))
        self.assertNotIn("private body", json.dumps(events))
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.sqlite3"
            provider = Mock(model=Model("openai", "mock"))
            provider.complete.side_effect = ProviderError("HTTP 503")
            with journal(database), self.assertLogs("diagnostic_ai_lab.experiment", "ERROR"):
                run_experiment("demo", [case], [provider], 3, SQLiteStore(database), live=False)
            path = next(journal_directory(database).glob("*.jsonl"))
            events, offset = read_events(path)
            self.assertEqual(events[-2]["kind"], "error")
            self.assertEqual(events[-1]["failed"], 1)
            with path.open("ab") as stream:
                stream.write(b'{"kind":')
            self.assertEqual(read_events(path, offset), ([], offset))
