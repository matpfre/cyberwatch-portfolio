"""Manual, local classification of existing synthetic alerts."""
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
import sqlite3

STATUSES = {"revisado": "Revisado", "falso_positivo": "Falso positivo"}
MAX_NOTE = 500
_CREATE = """
CREATE TABLE IF NOT EXISTS alert_reviews (
    success_id TEXT NOT NULL,
    rule TEXT NOT NULL,
    version INTEGER NOT NULL,
    note TEXT NOT NULL,
    reviewed_at TEXT NOT NULL,
    PRIMARY KEY (success_id, rule, version),
    FOREIGN KEY (success_id, rule, version) REFERENCES alerts (success_id, rule, version)
)
"""


def iter_reviews(database: Path):
    """Return the latest local note for each reviewed alert, without writing."""
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        if conn.execute(
            "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'alert_reviews'"
        ).fetchone():
            yield from conn.execute(
                "SELECT success_id, rule, version, note, reviewed_at FROM alert_reviews"
            )


def save_review(database: Path, key: tuple[str, str, int], status: str, note: str) -> None:
    if status not in STATUSES:
        raise ValueError("invalid_status")
    note = note.strip()
    if not 1 <= len(note) <= MAX_NOTE or "\x00" in note:
        raise ValueError("invalid_note")
    reviewed_at = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA foreign_keys=ON")
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            changed = conn.execute(
                "UPDATE alerts SET status = ? WHERE success_id = ? AND rule = ? AND version = ?",
                (status, *key),
            )
            if changed.rowcount != 1:
                raise ValueError("unknown_alert")
            conn.execute(_CREATE)
            conn.execute("""
                INSERT INTO alert_reviews (success_id, rule, version, note, reviewed_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(success_id, rule, version) DO UPDATE SET
                note = excluded.note, reviewed_at = excluded.reviewed_at
            """, (*key, note, reviewed_at))
