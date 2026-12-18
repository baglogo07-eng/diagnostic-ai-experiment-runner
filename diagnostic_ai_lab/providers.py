"""Provider protocol and native REST adapters."""
import json
import logging
import math
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Protocol, Sequence
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .progress import emit

RequestParts = tuple[str, dict[str, str], dict[str, Any]]

NAMES = ("openai", "anthropic", "gemini")
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Model:
    provider: str
    model: str
    max_tokens: int = 1024
    temperature: float | None = None


@dataclass(frozen=True)
class Message:
    role: str
    content: str


@dataclass(frozen=True)
class Reply:
    text: str
    reported_model: str | None = None
    request_id: str | None = None
    usage: dict[str, Any] | None = None


class Provider(Protocol):
    model: Model

    def complete(self, system: str, messages: Sequence[Message]) -> Reply: ...


class ProviderError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def retry_delay(header: str | None, attempt: int) -> float:
    if header:
        try:
            seconds = float(header)
        except ValueError:
            try:
                seconds = (parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds()
            except (ValueError, TypeError, OverflowError):
                seconds = -1
        if math.isfinite(seconds) and seconds >= 0:
            return seconds
    return min(2 ** attempt, 30)


class Transport:
    def __init__(self, timeout: float, attempts: int):
        if not math.isfinite(timeout) or timeout <= 0 or not 1 <= attempts <= 10:
            raise ValueError("Timeout must be positive and attempts must be between 1 and 10")
        self.timeout = timeout
        self.attempts = attempts
        self.opener = build_opener(NoRedirect())

    def post(self, provider: str, url: str, headers: dict[str, str],
             body: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
        request = Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
        for attempt in range(self.attempts):
            retry_after = None
            try:
                with self.opener.open(request, timeout=self.timeout) as response:
                    data = json.load(response)
                    if not isinstance(data, dict):
                        raise ProviderError(f"{provider} returned an invalid response")
                    return data, response.headers.get("x-request-id") or response.headers.get("request-id")
            except HTTPError as error:
                status = error.code
                retry_after = error.headers.get("Retry-After")
                error.close()
                reason = f"HTTP {status}"
                if status not in {408, 409, 429, 500, 502, 503, 504, 529}:
                    raise ProviderError(f"{provider} failed with {reason}") from None
            except (URLError, OSError):
                reason = "network error or timeout"
            except ValueError:
                raise ProviderError(f"{provider} returned invalid JSON") from None
            if attempt + 1 == self.attempts:
                raise ProviderError(f"{provider} failed after {self.attempts} attempts ({reason})")
            delay = retry_delay(retry_after, attempt)
            if delay > 120:
                raise ProviderError(f"{provider} requested a retry after {delay:g}s ({reason})")
            logger.warning("%s returned %s, retrying in %.1fs", provider, reason, delay)
            emit("retry", reason=reason, delay_seconds=delay, next_attempt=attempt + 2)
            time.sleep(delay)
        raise AssertionError("attempt limit validated at construction")


class RestProvider:
    def __init__(self, model: Model, key: str, transport: Transport):
        self.model = model
        self._key = key
        self.transport = transport

    def complete(self, system: str, messages: Sequence[Message]) -> Reply:
        url, headers, body = self.request(system, messages)
        data, request_id = self.transport.post(self.model.provider, url, headers, body)
        try:
            reply = self.parse(data, request_id)
            if not reply.text.strip():
                raise ValueError("empty reply")
            return reply
        except (KeyError, IndexError, TypeError, AttributeError, ValueError):
            raise ProviderError(f"{self.model.provider} returned no usable text") from None

    def settings(self, token_field: str) -> dict[str, Any]:
        settings = {token_field: self.model.max_tokens}
        if self.model.temperature is not None:
            settings["temperature"] = self.model.temperature
        return settings

    def request(self, system: str, messages: Sequence[Message]) -> RequestParts:
        raise NotImplementedError

    def parse(self, data: dict[str, Any], request_id: str | None) -> Reply:
        raise NotImplementedError


def chat_messages(messages: Sequence[Message]) -> list[dict[str, str]]:
    return [{"role": message.role, "content": message.content} for message in messages]


class OpenAI(RestProvider):
    def request(self, system: str, messages: Sequence[Message]) -> RequestParts:
        return "https://api.openai.com/v1/chat/completions", {
            "Authorization": f"Bearer {self._key}"
        }, {
            "model": self.model.model,
            "messages": [{"role": "system", "content": system}, *chat_messages(messages)],
            **self.settings("max_completion_tokens"),
        }

    def parse(self, data: dict[str, Any], request_id: str | None) -> Reply:
        return Reply(data["choices"][0]["message"]["content"], data.get("model"),
                     request_id, data.get("usage"))


class Anthropic(RestProvider):
    def request(self, system: str, messages: Sequence[Message]) -> RequestParts:
        return "https://api.anthropic.com/v1/messages", {
            "x-api-key": self._key, "anthropic-version": "2023-06-01",
        }, {
            "model": self.model.model, "system": system,
            "messages": chat_messages(messages), **self.settings("max_tokens"),
        }

    def parse(self, data: dict[str, Any], request_id: str | None) -> Reply:
        text = "".join(block["text"] for block in data["content"] if block["type"] == "text")
        return Reply(text, data.get("model"), request_id, data.get("usage"))


class Gemini(RestProvider):
    def request(self, system: str, messages: Sequence[Message]) -> RequestParts:
        model_id = quote(self.model.model.removeprefix("models/"), safe="")
        return (
            f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent",
            {"x-goog-api-key": self._key},
            {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [
                    {"role": "model" if message.role == "assistant" else "user",
                     "parts": [{"text": message.content}]} for message in messages
                ],
                "generationConfig": self.settings("maxOutputTokens"),
            },
        )

    def parse(self, data: dict[str, Any], request_id: str | None) -> Reply:
        parts = data["candidates"][0]["content"]["parts"]
        text = "".join(part["text"] for part in parts if "text" in part and not part.get("thought"))
        return Reply(text, data.get("modelVersion"), request_id, data.get("usageMetadata"))


@dataclass(frozen=True)
class Mock:
    model: Model
    delay: float = 0

    def complete(self, system: str, messages: Sequence[Message]) -> Reply:
        if self.delay:
            time.sleep(self.delay)
        if len(messages) == 1 and messages[-1].content.startswith("Patient opening"):
            return Reply('{"action":"ask","topic":"onset"}', self.model.model)
        research_fields = {"differential": "Mock alternative", "testing": "Mock test",
                           "safety": "Mock safety plan"} if '"differential"' in system else {}
        return Reply(json.dumps({
            **research_fields, "action": "final", "diagnosis": "migraine",
            "reasoning": "Offline fixture used to exercise the final-answer protocol.",
        }), self.model.model)


def configured_providers(live: bool, mock_delay: float = 0) -> list[Provider]:
    if not math.isfinite(mock_delay) or mock_delay < 0 or (live and mock_delay):
        raise ValueError("Mock delay must be nonnegative and is available only in mock mode")
    if not live:
        return [Mock(Model(name, "mock-v1"), mock_delay) for name in NAMES]
    transport = Transport(float(os.getenv("LAB_TIMEOUT", "60")), int(os.getenv("LAB_ATTEMPTS", "4")))
    providers: list[Provider] = []
    for name, adapter in zip(NAMES, (OpenAI, Anthropic, Gemini)):
        prefix = name.upper()
        key = os.getenv(f"{prefix}_API_KEY", "").strip()
        model = os.getenv(f"{prefix}_MODEL", "").strip()
        if not key or not model:
            raise ValueError(f"Set {prefix}_API_KEY and {prefix}_MODEL for live runs")
        max_tokens = int(os.getenv(f"{prefix}_MAX_TOKENS", "1024"))
        setting = os.getenv(f"{prefix}_TEMPERATURE")
        temperature = float(setting) if setting else None
        if max_tokens < 1 or (temperature is not None and not 0 <= temperature <= 2):
            raise ValueError(f"Invalid generation settings for {name}")
        providers.append(adapter(Model(name, model, max_tokens, temperature), key, transport))
    return providers
