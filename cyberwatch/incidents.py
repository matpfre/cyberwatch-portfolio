"""Manual incident queue for synthetic authentication alerts."""
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
import sqlite3

PRIORITIES = {"P1": 60, "P2": 240, "P3": 1440}
STATES = {
    "open": "Aberto", "triage": "Em triagem", "escalated": "Escalado",
    "resolved": "Resolvido", "false_positive": "Falso positivo",
}
NEXT = {
    "open": ("triage",), "triage": ("escalated", "resolved", "false_positive"),
    "escalated": ("triage", "resolved", "false_positive"), "resolved": (),
    "false_positive": (),
}
CLOSED = {"resolved", "false_positive"}
MAX_NOTE = 500
TICKET_SQL = """
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY,
    success_id TEXT NOT NULL,
    rule TEXT NOT NULL,
    version INTEGER NOT NULL,
    priority TEXT NOT NULL CHECK (priority IN ('P1','P2','P3')),
    status TEXT NOT NULL
        CHECK (status IN ('open','triage','escalated','resolved','false_positive')),
    opened_at TEXT NOT NULL,
    due_at TEXT NOT NULL,
    closed_at TEXT,
    UNIQUE (success_id, rule, version),
    FOREIGN KEY (success_id, rule, version) REFERENCES alerts(success_id, rule, version)
)
"""
EVENT_SQL = """
CREATE TABLE IF NOT EXISTS incident_events (
    id INTEGER PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id),
    status TEXT NOT NULL,
    changed_at TEXT NOT NULL,
    note TEXT NOT NULL
)
"""
FIELDS = "id, success_id, rule, version, priority, status, opened_at, due_at, closed_at"


@dataclass(frozen=True, slots=True)
class Incident:
    id: int
    success_id: str
    rule: str
    version: int
    priority: str
    status: str
    opened_at: str
    due_at: str
    closed_at: str | None


@contextmanager
def connection(database: Path, mode: str) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(database.resolve().as_uri() + f"?mode={mode}", uri=True)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA foreign_keys=ON")
        yield conn


def timestamp(value: datetime) -> str:
    if value.utcoffset() is None:
        raise ValueError("invalid_clock")
    return value.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def clean_note(note: str) -> str:
    note = note.strip()
    if not 1 <= len(note) <= MAX_NOTE or "\x00" in note:
        raise ValueError("invalid_note")
    return note


def open_incident(
    database: Path, key: tuple[str, str, int], priority: str, note: str,
    *, now: datetime | None = None,
) -> tuple[int, bool]:
    if priority not in PRIORITIES:
        raise ValueError("invalid_priority")
    note = clean_note(note)
    start = now if now is not None else datetime.now(UTC)
    opened, due = timestamp(start), timestamp(start + timedelta(minutes=PRIORITIES[priority]))
    with connection(database, "rw") as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        if not table_exists(conn, "alerts") or conn.execute(
            "SELECT 1 FROM alerts WHERE success_id=? AND rule=? AND version=?", key,
        ).fetchone() is None:
            raise ValueError("unknown_alert")
        conn.execute(TICKET_SQL)
        conn.execute(EVENT_SQL)
        existing = conn.execute(
            "SELECT id FROM incidents WHERE success_id=? AND rule=? AND version=?", key,
        ).fetchone()
        if existing:
            return existing[0], False
        cursor = conn.execute("""
            INSERT INTO incidents(success_id,rule,version,priority,status,opened_at,due_at)
            VALUES (?,?,?,?,'open',?,?)
        """, (*key, priority, opened, due))
        incident_id = cursor.lastrowid
        conn.execute(
            "INSERT INTO incident_events(incident_id,status,changed_at,note) VALUES (?,?,?,?)",
            (incident_id, "open", opened, note),
        )
        return incident_id, True


def advance_incident(
    database: Path, incident_id: int, status: str, note: str, *, now: datetime | None = None,
) -> None:
    note = clean_note(note)
    stamp = timestamp(now if now is not None else datetime.now(UTC))
    with connection(database, "rw") as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        if not table_exists(conn, "incidents"):
            raise ValueError("unknown_incident")
        old = conn.execute("SELECT status FROM incidents WHERE id=?", (incident_id,)).fetchone()
        if old is None:
            raise ValueError("unknown_incident")
        if status not in NEXT[old[0]]:
            raise ValueError("invalid_transition")
        previous = conn.execute(
            "SELECT changed_at FROM incident_events WHERE incident_id=? ORDER BY id DESC LIMIT 1",
            (incident_id,),
        ).fetchone()
        if previous and stamp < previous[0]:
            raise ValueError("invalid_clock")
        conn.execute(
            "UPDATE incidents SET status=?, closed_at=? WHERE id=?",
            (status, stamp if status in CLOSED else None, incident_id),
        )
        conn.execute(
            "INSERT INTO incident_events(incident_id,status,changed_at,note) VALUES (?,?,?,?)",
            (incident_id, status, stamp, note),
        )


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name=?", (name,),
    ).fetchone() is not None


def sla(incident: Incident, *, now: datetime | None = None) -> str:
    end = incident.closed_at or timestamp(now if now is not None else datetime.now(UTC))
    if incident.closed_at:
        return "Encerrado em atraso" if end > incident.due_at else "Encerrado no prazo"
    return "Atrasado" if end > incident.due_at else "No prazo"


def list_incidents(database: Path, *, now: datetime | None = None) -> list[Incident]:
    instant = now if now is not None else datetime.now(UTC)
    with connection(database, "ro") as conn:
        if not table_exists(conn, "incidents"):
            return []
        tickets = [Incident(*row) for row in conn.execute(f"SELECT {FIELDS} FROM incidents")]
    return sorted(tickets, key=lambda item: (
        item.closed_at is not None, sla(item, now=instant) != "Atrasado",
        item.priority, item.due_at, item.id,
    ))


def history(database: Path, incident_id: int) -> list[tuple[str, str, str]]:
    with connection(database, "ro") as conn:
        if not table_exists(conn, "incident_events"):
            return []
        return conn.execute(
            "SELECT status,changed_at,note FROM incident_events WHERE incident_id=? ORDER BY id",
            (incident_id,),
        ).fetchall()
