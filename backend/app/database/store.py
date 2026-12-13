"""Short-lived connections, parameterized queries, atomic writes and versioned migrations."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def uid() -> str:
    return str(uuid4())


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        bootstrap = sqlite3.connect(path, timeout=10)
        try:
            bootstrap.execute("PRAGMA journal_mode=WAL")
        finally:
            bootstrap.close()
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY)")
            for script in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
                if not db.execute(
                    "SELECT 1 FROM schema_migrations WHERE version=?", (script.stem,)
                ).fetchone():
                    # execute statements individually: executescript would implicitly commit.
                    statement = ""
                    for char in script.read_text():
                        statement += char
                        if char == ";" and sqlite3.complete_statement(statement):
                            db.execute(statement)
                            statement = ""
                    if statement.strip():
                        db.execute(statement)
                    db.execute("INSERT INTO schema_migrations VALUES (?)", (script.stem,))

    @contextmanager
    def transaction(self, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
        try:
            with db:
                yield db
        finally:
            db.close()

    def all(self, sql: str, args: tuple = ()) -> list[dict[str, Any]]:
        with self.transaction() as db:
            return [dict(row) for row in db.execute(sql, args).fetchall()]

    def one(self, sql: str, args: tuple = ()) -> dict[str, Any] | None:
        rows = self.all(sql, args)
        return rows[0] if rows else None

    def execute(self, sql: str, args: tuple = ()) -> None:
        with self.transaction() as db:
            db.execute(sql, args)

    def insert(self, table: str, values: dict[str, Any]) -> None:
        # Table/column names come only from application code, never directly from requests.
        columns = ",".join(values)
        placeholders = ",".join("?" for _ in values)
        self.execute(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})", tuple(values.values()))

    def audit(self, kind: str, message: str, actor: str | None = None) -> None:
        self.insert(
            "system_events", dict(id=uid(), kind=kind, actor_id=actor, message=message, created_at=utcnow())
        )
