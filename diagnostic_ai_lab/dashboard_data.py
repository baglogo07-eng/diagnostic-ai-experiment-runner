"""Read-only dashboard projections and historical pilot usage estimates."""
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from typing import Any

# Standard USD per million tokens, verified for the December 2026 pilot.
# Columns: input, output, cache read, 5m cache write, 1h cache write.
RATES = {
    ("openai", "gpt-6.2-sol"): ("2", "10", ".10", "2.50", "5"),
    ("anthropic", "claude-sonnet-4-6"): ("3", "15", ".30", "3.75", "6"),
    ("gemini", "gemini-3.8-flash"): (".75", "3.75", ".075", "0", "0"),
}


def experiment_ids(database: Path) -> list[str]:
    if not database.is_file():
        return []
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
        return [row[0] for row in db.execute("SELECT id FROM experiments ORDER BY rowid DESC")]


def reply_usage(provider: str, usage: dict[str, Any]) -> tuple[int, int, int, int, int] | None:
    if provider == "openai" and {"prompt_tokens", "completion_tokens"} <= usage.keys():
        details = usage.get("prompt_tokens_details") or {}
        return (usage["prompt_tokens"], usage["completion_tokens"], details.get("cached_tokens", 0),
                details.get("cache_write_tokens", 0), 0)
    if provider == "anthropic" and {"input_tokens", "output_tokens"} <= usage.keys():
        cache = usage.get("cache_creation") or {}
        cached = usage.get("cache_read_input_tokens", 0)
        short = cache.get("ephemeral_5m_input_tokens", usage.get("cache_creation_input_tokens", 0))
        long = cache.get("ephemeral_1h_input_tokens", 0)
        return usage["input_tokens"] + cached + short + long, usage["output_tokens"], cached, short, long
    if provider == "gemini" and "promptTokenCount" in usage and (
        "candidatesTokenCount" in usage or "thoughtsTokenCount" in usage
    ):
        output = usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0)
        return usage["promptTokenCount"], output, usage.get("cachedContentTokenCount", 0), 0, 0
    return None


def summarize_usage(row: dict[str, Any]) -> dict[str, Any]:
    model = row["model"]
    key = model["provider"], model["model"]
    rate = RATES.get(key) if row["started_at"][:7] == "2026-12" else None
    input_tokens = output_tokens = covered = missing = priced = 0
    cost = Decimal(0)
    versions = set()
    for entry in row["transcript"]:
        reply = entry.get("reply")
        if not reply:
            continue
        reported = reply.get("reported_model")
        if reported:
            versions.add(reported)
        usage = reply.get("usage") or {}
        counts = reply_usage(key[0], usage)
        if counts is None or any(type(n) is not int or n < 0 for n in counts):
            missing += 1
            continue
        inputs, outputs, read, short, long = counts
        input_tokens += inputs
        output_tokens += outputs
        covered += 1
        if (rate is None or reported not in (None, key[1]) or
                usage.get("service_tier") not in (None, "default", "standard") or read + short + long > inputs):
            continue
        units = inputs - read - short - long, outputs, read, short, long
        cost += sum(n * Decimal(p) for n, p in zip(units, rate)) / 1_000_000
        priced += 1
    return {
        "input_tokens": input_tokens if covered else None,
        "output_tokens": output_tokens if covered else None,
        "usage_incomplete": bool(missing),
        "estimated_usd": format(cost, ".8f") if priced else None,
        "cost_incomplete": priced < covered + missing,
        "reported_models": sorted(versions),
    }
