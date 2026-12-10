"""SQLite repository for normalized events."""
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import sqlite3

from cyberwatch.detection import RULE, VERSION, WINDOW_SECONDS, scan_ordered
from cyberwatch.events import AuthEvent
from cyberwatch.ingest import InputError, ParsedFile, RowError, read_jsonl

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY NOT NULL,
    timestamp TEXT NOT NULL,
    principal TEXT NOT NULL,
    source TEXT NOT NULL,
    outcome TEXT NOT NULL CHECK (outcome IN ('success', 'failure'))
)
"""
_FIELDS = "event_id, timestamp, principal, source, outcome"


@dataclass(frozen=True, slots=True)
class ImportResult:
    inserted: int
    repeated: int
    errors: tuple[RowError, ...]

    @property
    def invalid(self) -> int:
        return len(self.errors)


def _import(connection: sqlite3.Connection, parsed: ParsedFile) -> ImportResult:
    inserted = repeated = 0
    errors = list(parsed.errors)
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        connection.execute(_SCHEMA)
        for line, event in parsed.events:
            values = (
                event.event_id, event.timestamp_text, event.principal, event.source, event.outcome,
            )
            existing = connection.execute(
                f"SELECT {_FIELDS} FROM events WHERE event_id = ?", (event.event_id,),
            ).fetchone()
            if existing == values:
                repeated += 1
            elif existing is not None:
                errors.append(RowError(line, "id_conflict"))
            else:
                connection.execute(
                    f"INSERT INTO events ({_FIELDS}) VALUES (?, ?, ?, ?, ?)", values,
                )
                inserted += 1
    return ImportResult(inserted, repeated, tuple(sorted(errors, key=lambda error: error.line)))


def import_jsonl(source: Path, database: Path) -> ImportResult:
    if source.resolve() == database.resolve() or (
        source.is_file() and database.is_file() and source.samefile(database)
    ):
        raise InputError("input_equals_database")
    parsed = read_jsonl(source)
    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA trusted_schema=OFF")
        return _import(connection, parsed)


def iter_events(database: Path):
    """Yield ordered rows from an existing SQLite database, never creating it."""
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        connection.execute("PRAGMA trusted_schema=OFF")
        yield from connection.execute(f"SELECT {_FIELDS} FROM events ORDER BY timestamp, event_id")


_ALERT_SCHEMA = """
CREATE TABLE IF NOT EXISTS alerts (
    success_id TEXT NOT NULL REFERENCES events(event_id),
    rule TEXT NOT NULL,
    version INTEGER NOT NULL,
    failure_ids TEXT NOT NULL,
    window_seconds INTEGER NOT NULL,
    severity TEXT NOT NULL DEFAULT 'media',
    status TEXT NOT NULL DEFAULT 'novo',
    PRIMARY KEY (success_id, rule, version)
)
"""
_SORTED_EVENTS = f"SELECT {_FIELDS} FROM events ORDER BY timestamp, event_id"


def detect_alerts(database: Path) -> tuple[int, int]:
    """Detect against one snapshot, preserving review status and refreshing evidence."""
    new = updated = 0
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=rw", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA foreign_keys=ON")
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(_ALERT_SCHEMA)
            rows = conn.execute(_SORTED_EVENTS)
            events = (AuthEvent(eid, datetime.fromisoformat(ts), principal, source, outcome)
                      for eid, ts, principal, source, outcome in rows)
            for match in scan_ordered(events):
                identity = (match.success.event_id, RULE, VERSION)
                evidence = json.dumps(match.failure_ids, separators=(",", ":"))
                row = conn.execute(
                    "SELECT failure_ids FROM alerts WHERE success_id = ? AND rule = ? AND version = ?",
                    identity,
                ).fetchone()
                if row is None:
                    conn.execute(
                        "INSERT INTO alerts (success_id, rule, version, failure_ids, window_seconds)"
                        " VALUES (?, ?, ?, ?, ?)",
                        (*identity, evidence, WINDOW_SECONDS),
                    )
                    new += 1
                elif row[0] != evidence:
                    conn.execute(
                        "UPDATE alerts SET failure_ids = ? WHERE success_id = ? AND rule = ? AND version = ?",
                        (evidence, *identity),
                    )
                    updated += 1
    return new, updated


def iter_alerts(database: Path):
    """Read alerts without creating a database or a table."""
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        if conn.execute("SELECT 1 FROM sqlite_schema WHERE name = 'events' AND type = 'table'").fetchone() is None:
            raise sqlite3.DatabaseError("missing_events")
        if conn.execute("SELECT 1 FROM sqlite_schema WHERE name = 'alerts' AND type = 'table'").fetchone() is None:
            return
        cursor = conn.execute("""
            SELECT e.timestamp, a.success_id, e.principal, e.source, a.rule, a.version,
                   a.window_seconds, a.severity, a.status, a.failure_ids
            FROM alerts AS a JOIN events AS e ON e.event_id = a.success_id
            ORDER BY e.timestamp, a.success_id, a.rule, a.version
        """)
        fields = [col[0] for col in cursor.description]
        for row in cursor:
            record = dict(zip(fields, row))
            record["failure_ids"] = json.loads(record["failure_ids"])
            yield record
