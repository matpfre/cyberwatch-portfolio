"""Combine evidence from the built-in, fictional SOC exercise only."""
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from cyberwatch.detection import RULE, VERSION
from cyberwatch.storage import iter_alerts, iter_events

DEMO_KEY = ("evt-004", RULE, VERSION)
DEMO_LOGIN = ("evt-004", "2026-01-01T10:04:00Z", "demo-a", "demo-desk", "success")
AUTH_OUTCOME = {"success": "Sucesso", "failure": "Falha"}


@dataclass(frozen=True, slots=True)
class Access:
    id: str
    timestamp: str
    principal: str
    source: str
    resource: str
    outcome: str


@dataclass(frozen=True, slots=True)
class Evidence:
    id: str
    timestamp: str
    stream: str
    description: str


# Local teaching records, not traffic or calls to a system.
SAMPLE_ACCESS = (
    Access("res-01", "2026-01-01T10:05:00Z", "demo-a", "demo-desk", "Relatório fictício", "Negado"),
    Access("res-02", "2026-01-01T10:06:00Z", "demo-b", "demo-desk", "Relatório fictício", "Permitido"),
    Access("res-03", "2026-01-01T10:07:00Z", "demo-a", "demo-desk", "Catálogo fictício", "Permitido"),
    Access("res-04", "2026-01-01T10:08:00Z", "demo-a", "demo-lab", "Catálogo fictício", "Permitido"),
    Access("res-05", "2026-01-01T10:15:00Z", "demo-a", "demo-desk", "Catálogo fictício", "Permitido"),
)


def correlate_access(
    start: str, principal: str, source: str, records: tuple[Access, ...],
) -> tuple[Access, ...]:
    opened = datetime.fromisoformat(start)
    stop = opened + timedelta(minutes=10)
    return tuple(row for row in records if (
        row.principal == principal and row.source == source
        and opened <= datetime.fromisoformat(row.timestamp) < stop
    ))


def timeline(database: Path, key: tuple[str, str, int]) -> list[Evidence]:
    """Return no fabricated evidence for alerts outside the built-in demo."""
    if key != DEMO_KEY:
        return []
    alert = next((row for row in iter_alerts(database)
                  if (row["success_id"], row["rule"], row["version"]) == key), None)
    if alert is None:
        return []
    location = {row[0]: row for row in iter_events(database)}
    login = location.get(key[0])
    if login != DEMO_LOGIN:
        return []
    _, start, principal, source, _ = login
    evidence = [
        Evidence(eid, stamp, "Autenticação", AUTH_OUTCOME[result])
        for eid in (*alert["failure_ids"], key[0])
        if (row := location.get(eid)) is not None
        for _, stamp, _, _, result in (row,)
    ]
    evidence += [
        Evidence(row.id, row.timestamp, "Acesso a recurso", f"{row.outcome} · {row.resource}")
        for row in correlate_access(start, principal, source, SAMPLE_ACCESS)
    ]
    return sorted(evidence, key=lambda row: (row.timestamp, row.id))
