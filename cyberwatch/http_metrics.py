"""Offline triage of synthetic, aggregated one-minute HTTP metrics."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import median

from cyberwatch.events import InvalidEvent, UTC_TIMESTAMP, _decode_jsonl_object
from cyberwatch.ingest import InputError, bounded_lines

ROUTES = {("GET", "/sales"), ("POST", "/sales"), ("GET", "/analytics")}
FIELDS = {"start_utc", "method", "route", "requests", "errors_5xx", "p95_ms"}
MIN_BASELINE = 3


@dataclass(frozen=True, slots=True)
class Window:
    start: str
    method: str
    route: str
    requests: int
    errors: int
    p95: int

    @property
    def key(self) -> tuple[str, str]:
        return self.method, self.route


def parse_window(raw: bytes) -> Window:
    obj = _decode_jsonl_object(raw)
    if set(obj) != FIELDS:
        raise InvalidEvent("invalid_fields")
    stamp, method, route = (obj[key] for key in ("start_utc", "method", "route"))
    if not all(isinstance(v, str) for v in (stamp, method, route)):
        raise InvalidEvent("invalid_type")
    if (method, route) not in ROUTES:
        raise InvalidEvent("invalid_route")
    if not UTC_TIMESTAMP.fullmatch(stamp) or stamp[-3:] != "00Z":
        raise InvalidEvent("invalid_window_start")
    try:
        datetime.fromisoformat(stamp)
    except ValueError:
        raise InvalidEvent("invalid_window_start") from None
    count, errors, p95 = (obj[key] for key in ("requests", "errors_5xx", "p95_ms"))
    if any(type(value) is not int for value in (count, errors, p95)):
        raise InvalidEvent("invalid_type")
    if not (0 <= errors <= count <= 10_000_000 and 0 <= p95 <= 600_000):
        raise InvalidEvent("invalid_metrics")
    if count == 0 and p95 != 0:
        raise InvalidEvent("invalid_metrics")
    return Window(stamp, method, route, count, errors, p95)


def read_windows(path: Path, role: str) -> list[Window]:
    windows = []
    seen = set()
    for line, payload in bounded_lines(path):
        try:
            window = parse_window(payload)
        except InvalidEvent as exc:
            raise InputError(f"{role}_line_{line}: {exc}") from None
        key = (window.start, *window.key)
        if key in seen:
            raise InputError(f"{role}_line_{line}: duplicate_window")
        seen.add(key)
        windows.append(window)
    return windows


def analyze(baseline: list[Window], observations: list[Window]) -> list[dict]:
    by_route = defaultdict(list)
    for window in baseline:
        by_route[window.key].append(window)
    profiles = {
        key: (max(w.start for w in items), median(w.requests for w in items))
        for key, items in by_route.items() if len(items) >= MIN_BASELINE
    }
    results = []
    for w in sorted(observations, key=lambda w: (w.start, *w.key)):
        result = {
            "start_utc": w.start, "method": w.method, "route": w.route,
            "requests": w.requests, "errors_5xx": w.errors,
            "error_percent": round(100 * w.errors / w.requests, 2) if w.requests else None,
            "p95_ms": w.p95, "baseline_requests_median": None, "status": "baseline_insuficiente",
            "sinais": [],
        }
        profile = profiles.get(w.key)
        if profile:
            latest, reference = profile
            if latest >= w.start:
                raise InputError("baseline_not_before_observation")
            if reference > 0:
                result["baseline_requests_median"] = reference
                peak = w.requests >= reference * 2
                errors = w.requests > 0 and 100 * w.errors >= 5 * w.requests
                latency = w.p95 >= 500
                result["sinais"] = [label for active, label in (
                    (peak, "volume_elevado"), (errors, "taxa_5xx_elevada"), (latency, "p95_elevado"),
                ) if active]
                result["status"] = (
                    "alerta_sobrecarga" if peak and (errors or latency) else
                    "pico_sem_degradacao" if peak else
                    "degradacao_sem_pico" if errors or latency else "normal"
                )
        results.append(result)
    return results
