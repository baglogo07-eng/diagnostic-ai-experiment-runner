"""SQLite storage with a replaceable repository interface."""
import json
import sqlite3
from contextlib import closing, contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any, Callable, Iterator, Protocol

from .interview import Interview


class Store(Protocol):
    def register(self, experiment_id: str, manifest: dict[str, Any]) -> None: ...
    def run_once(self, experiment_id: str, case_id: str, provider: str,
                 run: Callable[[], Interview]) -> bool: ...
    def results(self, experiment_id: str) -> list[dict[str, Any]]: ...
    def record_failure(self, result: Interview, error: str) -> None: ...


class SQLiteStore:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS experiments (
                    id TEXT PRIMARY KEY, manifest TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS interviews (
                    experiment_id TEXT NOT NULL REFERENCES experiments(id),
                    case_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    result TEXT NOT NULL,
                    PRIMARY KEY (experiment_id, case_id, provider)
                );
                CREATE TABLE IF NOT EXISTS interview_failures (
                    id INTEGER PRIMARY KEY,
                    experiment_id TEXT NOT NULL REFERENCES experiments(id),
                    case_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    error TEXT NOT NULL,
                    result TEXT NOT NULL
                );
            """)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            yield db

    def register(self, experiment_id: str, manifest: dict[str, Any]) -> None:
        encoded = json.dumps(manifest, sort_keys=True, allow_nan=False)
        with self.connection() as db:
            db.execute("INSERT INTO experiments VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
                       (experiment_id, encoded))
            saved, = db.execute("SELECT manifest FROM experiments WHERE id = ?", (experiment_id,)).fetchone()
            if saved != encoded:
                raise ValueError("Experiment settings or cases changed. Use a new experiment ID.")

    def manifest(self, experiment_id: str) -> dict[str, Any]:
        with self.connection() as db:
            row = db.execute("SELECT manifest FROM experiments WHERE id = ?", (experiment_id,)).fetchone()
        if row is None:
            raise ValueError("Unknown experiment ID")
        return json.loads(row[0])

    def run_once(self, experiment_id: str, case_id: str, provider: str,
                 run: Callable[[], Interview]) -> bool:
        key = (experiment_id, case_id, provider)
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("""
                SELECT 1 FROM interviews WHERE experiment_id = ? AND case_id = ? AND provider = ?
            """, key).fetchone():
                return False
            result = run()
            db.execute("INSERT INTO interviews VALUES (?, ?, ?, ?)", (*key, json.dumps(asdict(result))))
            return True

    def record_failure(self, result: Interview, error: str) -> None:
        with self.connection() as db:
            db.execute("""
                INSERT INTO interview_failures (experiment_id, case_id, provider, error, result)
                VALUES (?, ?, ?, ?, ?)
            """, (result.experiment_id, result.case_id, result.model.provider, error, json.dumps(asdict(result))))

    def results(self, experiment_id: str) -> list[dict[str, Any]]:
        with self.connection() as db:
            if not db.execute("SELECT 1 FROM experiments WHERE id = ?", (experiment_id,)).fetchone():
                raise ValueError("Unknown experiment ID")
            rows = db.execute("""
                SELECT result FROM interviews WHERE experiment_id = ? ORDER BY case_id, provider
            """, (experiment_id,))
            return [json.loads(row[0]) for row in rows]
