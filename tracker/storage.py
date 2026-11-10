"""SQLite persistence for activity sessions."""
from __future__ import annotations

import logging
import sqlite3
import time
from datetime import datetime
from typing import Any, List, Optional

from . import config

log = logging.getLogger(__name__)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    app_name TEXT NOT NULL,
    window_title TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'foreground',
    started_at REAL NOT NULL,
    ended_at REAL,
    duration_seconds REAL NOT NULL DEFAULT 0,
    last_heartbeat REAL,
    date TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sessions_date ON sessions(date);
CREATE INDEX IF NOT EXISTS idx_sessions_app ON sessions(app_name);
"""


def _connect(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or str(config.db_path())
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def _date_from_ts(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d")


def init_db(db_path: Optional[str] = None) -> None:
    conn = _connect(db_path)
    try:
        conn.executescript(_SCHEMA)
        _migrate(conn)
        conn.commit()
        log.debug("database initialized at %s", db_path or config.db_path())
    finally:
        conn.close()


def _migrate(conn: sqlite3.Connection) -> None:
    """Add columns that may be missing from an older database."""
    cols = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
    if "last_heartbeat" not in cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN last_heartbeat REAL")
    if "kind" not in cols:
        conn.execute("ALTER TABLE sessions ADD COLUMN kind TEXT NOT NULL DEFAULT 'foreground'")
        # One-time backfill: audio sessions were written with an empty window title.
        conn.execute("UPDATE sessions SET kind = 'audio' WHERE window_title = ''")


def recover_open_sessions(db_path: Optional[str] = None) -> None:
    """Close sessions left open by a crash, keeping time up to the last heartbeat."""
    conn = _connect(db_path)
    try:
        rows = conn.execute(
            "SELECT id, started_at, last_heartbeat FROM sessions WHERE ended_at IS NULL"
        ).fetchall()
        for sid, started_at, last_hb in rows:
            close_ts = last_hb if last_hb is not None else started_at
            conn.execute(
                "UPDATE sessions SET ended_at = ?, duration_seconds = ?, last_heartbeat = NULL"
                " WHERE id = ?",
                (close_ts, max(0.0, close_ts - started_at), sid),
            )
        conn.commit()
        if rows:
            log.warning("recovered %d open session(s) from a previous run", len(rows))
    finally:
        conn.close()


def start_session(
    app_name: str,
    window_title: str,
    started_at: Optional[float] = None,
    date: Optional[str] = None,
    kind: Optional[str] = None,
    db_path: Optional[str] = None,
) -> int:
    started_at = started_at if started_at is not None else time.time()
    date = date or _date_from_ts(started_at)
    kind = kind or "foreground"
    conn = _connect(db_path)
    try:
        cur = conn.execute(
            "INSERT INTO sessions (app_name, window_title, kind, started_at, duration_seconds, last_heartbeat, date)"
            " VALUES (?, ?, ?, ?, 0, ?, ?)",
            (app_name, window_title, kind, started_at, started_at, date),
        )
        conn.commit()
        return cur.lastrowid or 0
    finally:
        conn.close()


def end_session(
    session_id: int,
    ended_at: Optional[float] = None,
    db_path: Optional[str] = None,
) -> Optional[dict]:
    ended_at = ended_at if ended_at is not None else time.time()
    conn = _connect(db_path)
    try:
        row = conn.execute(
            "SELECT started_at FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
        if row is None:
            return None
        started_at = row[0]
        duration = max(0.0, ended_at - started_at)
        conn.execute(
            "UPDATE sessions SET ended_at = ?, duration_seconds = ?, last_heartbeat = NULL WHERE id = ?",
            (ended_at, duration, session_id),
        )
        conn.commit()
        return {
            "id": session_id,
            "started_at": started_at,
            "ended_at": ended_at,
            "duration_seconds": duration,
        }
    finally:
        conn.close()


def heartbeat(session_id: int, ts: float, db_path: Optional[str] = None) -> None:
    """Update the live duration and last-heartbeat timestamp of an open session."""
    conn = _connect(db_path)
    try:
        conn.execute(
            "UPDATE sessions SET last_heartbeat = ?, duration_seconds = ? - started_at"
            " WHERE id = ? AND ended_at IS NULL",
            (ts, ts, session_id),
        )
        conn.commit()
    finally:
        conn.close()


def delete_session(session_id: int, db_path: Optional[str] = None) -> None:
    conn = _connect(db_path)
    try:
        conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        conn.commit()
    finally:
        conn.close()


def get_sessions(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db_path: Optional[str] = None,
) -> List[dict]:
    conn = _connect(db_path)
    try:
        query = (
            "SELECT id, app_name, window_title, kind, started_at, ended_at,"
            " duration_seconds, date FROM sessions"
        )
        conds: List[str] = []
        params: List[Any] = []
        if start_date:
            conds.append("date >= ?")
            params.append(start_date)
        if end_date:
            conds.append("date <= ?")
            params.append(end_date)
        if conds:
            query += " WHERE " + " AND ".join(conds)
        query += " ORDER BY started_at ASC"
        rows = conn.execute(query, params).fetchall()
        return [
            {
                "id": r[0],
                "app_name": r[1],
                "window_title": r[2],
                "kind": r[3],
                "started_at": r[4],
                "ended_at": r[5],
                "duration_seconds": r[6],
                "date": r[7],
            }
            for r in rows
        ]
    finally:
        conn.close()
