"""Deterministic defensive rule over already-recorded synthetic events."""
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import timedelta
from itertools import groupby
from typing import Iterable, Iterator

from cyberwatch.events import AuthEvent

RULE = "falhas-seguidas-de-sucesso"
VERSION = 1
WINDOW_SECONDS = 300
MIN_FAILURES = 3


@dataclass(frozen=True, slots=True)
class Detection:
    success: AuthEvent
    failure_ids: tuple[str, ...]


def scan_ordered(events: Iterable[AuthEvent]) -> Iterator[Detection]:
    """Process rows ordered by (timestamp, event_id), retaining only recent failures."""
    by_key: dict[tuple[str, str], deque[str]] = defaultdict(deque)
    recent: deque[AuthEvent] = deque()
    for timestamp, group in groupby(events, key=lambda event: event.timestamp):
        while recent and timestamp - recent[0].timestamp > timedelta(seconds=WINDOW_SECONDS):
            older = recent.popleft()
            old_key = (older.principal, older.source)
            bucket = by_key[old_key]
            bucket.popleft()
            if not bucket:
                del by_key[old_key]
        # Check successes before making this timestamp's failures visible.
        current = []
        for event in group:
            key = (event.principal, event.source)
            if event.outcome == "failure":
                current.append(event)
            else:
                failures = by_key.get(key, ())
                if len(failures) >= MIN_FAILURES:
                    yield Detection(event, tuple(failures))
        for event in current:
            recent.append(event)
            by_key[(event.principal, event.source)].append(event.event_id)
