"""SQLite connection + schema bootstrap."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from stockprompt.config import settings

_SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def _connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or settings.db_path
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db(db_path: Path | None = None) -> None:
    """Create tables if missing. Safe to call repeatedly."""
    sql = _SCHEMA_PATH.read_text(encoding="utf-8")
    with _connect(db_path) as conn:
        conn.executescript(sql)


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    init_db()
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def log_ingest(
    kind: str,
    *,
    ticker: str | None = None,
    params: dict | None = None,
    rows: int | None = None,
    status: str = "ok",
    error: str | None = None,
) -> None:
    with connection() as conn:
        conn.execute(
            """INSERT INTO ingest_log (kind, ticker, params, rows, status, error, ran_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                kind,
                ticker,
                json.dumps(params, ensure_ascii=False) if params else None,
                rows,
                status,
                error,
                now_iso(),
            ),
        )
