import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from diagnostic_ai_lab.cases import UNSUPPORTED, load_cases
from diagnostic_ai_lab.cli import main
from diagnostic_ai_lab.evaluation import evaluate
from diagnostic_ai_lab.interview import interview
from diagnostic_ai_lab.providers import (
    Anthropic, Gemini, Message, Model, OpenAI, ProviderError, Reply, Transport,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class PatientTests(unittest.TestCase):
    def test_topic_matching_and_fallback(self):
        case, _ = load_cases(EXAMPLES / "fictional_cases.json")
        self.assertEqual(case.answer("  ONSET "), case.topics["onset"].response)
        self.assertEqual(case.answer("unsupported"), UNSUPPORTED)

    def test_import_rejects_answer_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cases.json"
            cases = json.loads((EXAMPLES / "fictional_cases.json").read_text())
            cases[0]["diagnosis"] = "hidden"
            path.write_text(json.dumps(cases))
            with self.assertRaisesRegex(ValueError, "topics only"):
                load_cases(path)

    def test_turn_limit_and_protocol_recovery(self):
        case, _ = load_cases(EXAMPLES / "fictional_cases.json")
        provider = Mock(model=Model("openai", "test"))
        provider.complete.side_effect = [Reply("not json"), Reply('{"action":"ask","topic":"onset"}')]
        result = interview("test", case, provider, 2)
        self.assertEqual((result.status, result.turns, result.prediction), ("turn_limit", 2, None))
        self.assertIn("Invalid response format", result.transcript[-2].message.content)


class ProviderTests(unittest.TestCase):
    def test_adapters_translate_common_messages_and_replies(self):
        expected = (
            (OpenAI, "openai", "api.openai.com", "max_completion_tokens",
             {"choices": [{"message": {"content": "ok"}}], "model": "version"}),
            (Anthropic, "anthropic", "api.anthropic.com", "max_tokens",
             {"content": [{"type": "text", "text": "ok"}], "model": "version"}),
            (Gemini, "gemini", "generativelanguage.googleapis.com", "maxOutputTokens",
             {"candidates": [{"content": {"parts": [{"text": "ok"}]}}], "modelVersion": "version"}),
        )
        for adapter, name, host, limit, payload in expected:
            with self.subTest(name=name):
                transport = Mock()
                transport.post.return_value = (payload, "id")
                provider = adapter(Model(name, "configured", 123, 0), "fixture", transport)
                messages = (Message("user", "opening"), Message("assistant", "ask"),
                            Message("user", "answer"))
                self.assertEqual(provider.complete("instructions", messages), Reply("ok", "version", "id"))
                _, url, headers, body = transport.post.call_args.args
                self.assertIn(host, url)
                self.assertIn("fixture", " ".join(headers.values()))
                settings = body.get("generationConfig", body)
                self.assertEqual((settings[limit], settings["temperature"]), (123, 0))
                self.assertIn("instructions", json.dumps(body))
                self.assertIn("opening", json.dumps(body))

    def test_rate_limit_retries_and_auth_error_does_not(self):
        transport = Transport(2, 2)
        transport.opener = Mock()
        response = Mock()
        response.__enter__ = Mock(return_value=io.BytesIO(b'{"ok":true}'))
        response.__exit__ = Mock(return_value=False)
        response.__enter__.return_value.headers = {}
        transport.opener.open.side_effect = [HTTPError("url", 429, "", {"Retry-After": "1"}, None), response]
        with patch("diagnostic_ai_lab.providers.time.sleep") as sleep:
            with self.assertLogs("diagnostic_ai_lab.providers", "WARNING"):
                self.assertEqual(transport.post("test", "https://example.com", {}, {}), ({"ok": True}, None))
            sleep.assert_called_once_with(1)
        transport.opener.reset_mock(side_effect=True)
        transport.opener.open.side_effect = HTTPError("url", 401, "", {}, None)
        with self.assertRaisesRegex(ProviderError, "401"):
            transport.post("test", "https://example.com", {}, {})
        transport.opener.open.assert_called_once()


class EvaluationTests(unittest.TestCase):
    def test_aliases_and_missing_predictions(self):
        row = {"case_id": "a", "model": {"provider": "mock"}, "complexity": "less", "turns": 3}
        results = [
            {**row, "prediction": {"diagnosis": "  LABEL X "}},
            {**row, "prediction": None},
        ]
        report = evaluate(results, {"a": {"label x"}})
        self.assertEqual(report["summary"][0]["accuracy"], 0.5)
        self.assertEqual(report["summary"][0]["no_diagnosis"], 1)
        with self.assertRaisesRegex(ValueError, "Missing answer keys"):
            evaluate(results, {})


class IntegrationTests(unittest.TestCase):
    def test_cli_matrix_resume_export_and_score(self):
        with tempfile.TemporaryDirectory() as directory:
            args = ["--db", str(Path(directory) / "lab.sqlite3"), "--experiment-id", "fixture"]
            run = ["run", *args, "--cases", str(EXAMPLES / "fictional_cases.json")]

            def invoke(command):
                with redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(main(command), 0)
                return json.loads(output.getvalue())

            self.assertEqual(invoke(run), {"completed": 6, "skipped": 0, "failed": 0})
            self.assertEqual(invoke(run), {"completed": 0, "skipped": 6, "failed": 0})
            results = invoke(["export", *args])
            self.assertEqual(len(results), 6)
            for row in results:
                self.assertEqual(row["turns"], 2)
                self.assertEqual(len(row["transcript"]), 5)
                self.assertNotIn("hyperthyroidism", json.dumps(row["transcript"]))
            report = invoke(["evaluate", *args, "--key", str(EXAMPLES / "fictional_key.json")])
            self.assertEqual(sum(row["correct"] for row in report["scores"]), 3)
            with self.assertLogs(level="ERROR"):
                self.assertEqual(main([*run, "--max-turns", "3"]), 1)
