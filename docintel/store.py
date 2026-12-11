"""Storage. One SQL implementation runs on SQLite (default, zero setup) and PostgreSQL."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Any, Callable

COLUMNS = ("id", "filename", "status", "text", "extracted", "invoice", "reasons", "dedupe_key",
           "created_at", "reviewed_by", "reviewed_at")
JSON_COLUMNS = {"extracted", "invoice", "reasons"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    status TEXT NOT NULL,
    text TEXT,
    extracted TEXT,
    invoice TEXT,
    reasons TEXT,
    dedupe_key TEXT,
    created_at TEXT NOT NULL,
    reviewed_by TEXT,
    reviewed_at TEXT
)
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SQLStore:
    def __init__(self, connect: Callable[[], Any], placeholder: str = "?"):
        self._conn = connect()
        self._ph = placeholder
        self._run(SCHEMA)

    def _run(self, sql: str, params: tuple = ()):
        cur = self._conn.cursor()
        cur.execute(sql.replace("?", self._ph), params)
        self._conn.commit()
        return cur

    @staticmethod
    def _row(row: tuple) -> dict:
        doc = dict(zip(COLUMNS, row))
        for key in JSON_COLUMNS:
            doc[key] = json.loads(doc[key]) if doc[key] else None
        return doc

    def add(self, doc: dict) -> None:
        values = [json.dumps(doc[c]) if c in JSON_COLUMNS else doc.get(c) for c in COLUMNS]
        self._run(f"INSERT INTO documents ({', '.join(COLUMNS)}) VALUES ({', '.join('?' * len(COLUMNS))})",
                  tuple(values))

    def get(self, doc_id: str) -> dict | None:
        rows = self._run(f"SELECT {', '.join(COLUMNS)} FROM documents WHERE id = ?", (doc_id,)).fetchall()
        return self._row(rows[0]) if rows else None

    def list(self, status: str | None = None, limit: int = 100) -> list[dict]:
        sql = f"SELECT {', '.join(COLUMNS)} FROM documents"
        params: tuple = ()
        if status:
            sql, params = sql + " WHERE status = ?", (status,)
        rows = self._run(sql + f" ORDER BY created_at, id LIMIT {int(limit)}", params).fetchall()
        return [self._row(r) for r in rows]

    def find_duplicate(self, dedupe_key: str) -> str | None:
        rows = self._run("SELECT id FROM documents WHERE dedupe_key = ? ORDER BY created_at LIMIT 1",
                         (dedupe_key,)).fetchall()
        return rows[0][0] if rows else None

    def update_review(self, doc_id: str, status: str, reviewer: str, invoice: dict | None = None,
                      reasons: list[str] | None = None) -> None:
        sets, params = ["status = ?", "reviewed_by = ?", "reviewed_at = ?"], [status, reviewer, now()]
        if invoice is not None:
            sets.append("invoice = ?")
            params.append(json.dumps(invoice))
        if reasons is not None:
            sets.append("reasons = ?")
            params.append(json.dumps(reasons))
        self._run(f"UPDATE documents SET {', '.join(sets)} WHERE id = ?", tuple(params + [doc_id]))


def SQLiteStore(path: str = ":memory:") -> SQLStore:
    return SQLStore(lambda: sqlite3.connect(path, check_same_thread=False), "?")


def PostgresStore(dsn: str) -> SQLStore:
    import psycopg2  # imported lazily so SQLite users do not need it

    return SQLStore(lambda: psycopg2.connect(dsn), "%s")
