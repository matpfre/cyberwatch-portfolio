"""Local manual reviews for alerts from synthetic HTTP windows."""
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from cyberwatch.review import MAX_NOTE, STATUSES

ALERT = "alerta_sobrecarga"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS http_reviews (
    evidence_id TEXT PRIMARY KEY NOT NULL,
    start_utc TEXT NOT NULL,
    method TEXT NOT NULL,
    route TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('revisado', 'falso_positivo')),
    note TEXT NOT NULL,
    reviewed_at TEXT NOT NULL
)
"""


def evidence_id(row: dict) -> str | None:
    if row["status"] != ALERT:
        return None
    canonical = json.dumps(row, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return sha256(("http-v1:" + canonical).encode()).hexdigest()


def load_http_reviews(database: Path) -> dict[str, tuple[str, str, str]]:
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        table = conn.execute(
            "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'http_reviews'"
        ).fetchone()
        if not table:
            return {}
        return {key: (status, note, date) for key, status, note, date in conn.execute(
            "SELECT evidence_id, status, note, reviewed_at FROM http_reviews"
        )}


def save_http_review(database: Path, row: dict, status: str, note: str) -> tuple[str, str, str]:
    key = evidence_id(row)
    if key is None:
        raise ValueError("not_an_alert")
    if status not in STATUSES:
        raise ValueError("invalid_status")
    note = note.strip()
    if not 1 <= len(note) <= MAX_NOTE or "\x00" in note:
        raise ValueError("invalid_note")
    stamp = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True, timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute(
                "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'events'"
            ).fetchone():
                raise sqlite3.DatabaseError("not_cyberwatch_database")
            conn.execute(_SCHEMA)
            conn.execute("""
                INSERT INTO http_reviews (evidence_id, start_utc, method, route, status, note, reviewed_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(evidence_id) DO UPDATE SET
                    status=excluded.status, note=excluded.note, reviewed_at=excluded.reviewed_at
            """, (key, row["start_utc"], row["method"], row["route"], status, note, stamp))
    return status, note, stamp
