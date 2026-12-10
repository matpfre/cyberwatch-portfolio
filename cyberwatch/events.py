"""Version 1 contract for synthetic authentication events."""

from dataclasses import dataclass
from datetime import UTC, datetime
import json
import re

FIELDS = {"event_id", "timestamp", "principal", "source", "outcome"}
LABEL = re.compile(r"[A-Za-z0-9_-]{1,64}", re.ASCII)
UTC_TIMESTAMP = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


class InvalidEvent(ValueError):
    """A fixed diagnostic code; never contains the content of an input row."""


@dataclass(frozen=True, slots=True)
class AuthEvent:
    event_id: str
    timestamp: datetime
    principal: str
    source: str
    outcome: str

    @property
    def timestamp_text(self) -> str:
        return self.timestamp.isoformat(timespec="seconds").replace("+00:00", "Z")


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise InvalidEvent("duplicate_key")
        result[key] = value
    return result


def _reject_constant(_value: str) -> None:
    raise InvalidEvent("invalid_json")


def _decode_jsonl_object(raw: bytes) -> dict[str, object]:
    try:
        line = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise InvalidEvent("invalid_utf8") from None
    if not line.strip():
        raise InvalidEvent("empty_line")
    try:
        obj = json.loads(line, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except InvalidEvent:
        raise
    except (ValueError, RecursionError):
        raise InvalidEvent("invalid_json") from None
    if not isinstance(obj, dict):
        raise InvalidEvent("invalid_fields")
    return obj


def parse_event(raw: bytes) -> AuthEvent:
    obj = _decode_jsonl_object(raw)
    if set(obj) != FIELDS:
        raise InvalidEvent("invalid_fields")
    if not all(isinstance(value, str) for value in obj.values()):
        raise InvalidEvent("invalid_type")
    if not all(LABEL.fullmatch(obj[key]) for key in ("event_id", "principal", "source")):
        raise InvalidEvent("invalid_label")
    if not UTC_TIMESTAMP.fullmatch(obj["timestamp"]):
        raise InvalidEvent("invalid_timestamp")
    try:
        timestamp = datetime.fromisoformat(obj["timestamp"]).astimezone(UTC)
    except ValueError:
        raise InvalidEvent("invalid_timestamp") from None
    if obj["outcome"] not in {"success", "failure"}:
        raise InvalidEvent("invalid_outcome")
    return AuthEvent(obj["event_id"], timestamp, obj["principal"], obj["source"], obj["outcome"])
