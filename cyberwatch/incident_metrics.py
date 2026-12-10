"""Local indicators for incidents, using the first recorded triage per ticket."""
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

from cyberwatch.incidents import Incident, connection, table_exists, timestamp


@dataclass(frozen=True, slots=True)
class Metrics:
    total: int
    opened: int
    overdue: int
    closed: int
    closed_in_time: int
    triaged: int
    median_triage_seconds: int | float | None

    @property
    def sla_percent(self) -> float | None:
        return self.closed_in_time / self.closed * 100 if self.closed else None


def summarize(
    tickets: list[Incident], triage_times: dict[int, str], *, now: datetime | None = None,
) -> Metrics:
    instant = timestamp(now if now is not None else datetime.now(UTC))
    active = overdue = closed = in_time = 0
    seconds = []
    for ticket in tickets:
        if ticket.closed_at is None:
            active += 1
            overdue += instant > ticket.due_at
        else:
            closed += 1
            in_time += ticket.closed_at <= ticket.due_at
        if ticket.id in triage_times:
            first = datetime.fromisoformat(triage_times[ticket.id])
            opened = datetime.fromisoformat(ticket.opened_at)
            seconds.append(int((first - opened).total_seconds()))
    return Metrics(
        len(tickets), active, overdue, closed, in_time, len(seconds),
        median(seconds) if seconds else None,
    )


def first_triage_times(database: Path) -> dict[int, str]:
    with connection(database, "ro") as conn:
        if not table_exists(conn, "incident_events"):
            return {}
        return dict(conn.execute("""
            SELECT incident_id, MIN(changed_at)
            FROM incident_events WHERE status='triage' GROUP BY incident_id
        """))
