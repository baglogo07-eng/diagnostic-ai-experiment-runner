"""Scoped progress events and local, append-only interview journals."""
import json
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator
from uuid import uuid4

Event = dict[str, Any]
Listener = Callable[[Event], None]
_listener: ContextVar[Listener | None] = ContextVar("progress_listener", default=None)
_context: ContextVar[Event] = ContextVar("progress_context", default={})


@contextmanager
def listen(listener: Listener) -> Iterator[None]:
    token = _listener.set(listener)
    try:
        yield
    finally:
        _listener.reset(token)


@contextmanager
def context(**fields: Any) -> Iterator[None]:
    token = _context.set({**_context.get(), **fields})
    try:
        yield
    finally:
        _context.reset(token)


def emit(kind: str, **fields: Any) -> None:
    listener = _listener.get()
    if listener is not None:
        listener({**_context.get(), **fields, "kind": kind,
                  "timestamp": datetime.now(timezone.utc).isoformat()})


def journal_directory(database: Path) -> Path:
    database = database.resolve()
    return database.with_name(database.name + ".events")


@contextmanager
def journal(database: Path) -> Iterator[None]:
    directory = journal_directory(database)
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / f"{uuid4().hex}.jsonl"
    with path.open("x", encoding="utf-8") as stream:
        path.chmod(0o600)

        def append(event: Event) -> None:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")
            stream.flush()

        with listen(append):
            yield
