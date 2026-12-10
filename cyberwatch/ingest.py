"""Bounded local JSONL ingestion; parse before opening the destination DB."""
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Iterator

from cyberwatch.events import AuthEvent, InvalidEvent, parse_event

MAX_FILE = 2 * 1024 * 1024
MAX_LINE = 4 * 1024


class InputError(ValueError):
    """A fixed fatal input error code."""


@dataclass(frozen=True, slots=True)
class RowError:
    line: int
    code: str


@dataclass(slots=True)
class ParsedFile:
    events: list[tuple[int, AuthEvent]]
    errors: list[RowError]


def bounded_lines(path: Path) -> Iterator[tuple[int, bytes]]:
    if not path.is_file():
        raise InputError("input_not_regular_file")
    total_bytes = 0
    with path.open("rb") as stream:
        line_number = 0
        while raw := stream.readline(MAX_LINE + 3):
            line_number += 1
            total_bytes += len(raw)
            payload = raw.removesuffix(b"\n")
            if payload != raw:
                payload = payload.removesuffix(b"\r")
            if total_bytes > MAX_FILE:
                raise InputError("file_too_large")
            if len(payload) > MAX_LINE:
                raise InputError("line_too_large")
            yield line_number, payload


def read_jsonl(path: Path) -> ParsedFile:
    output = ParsedFile([], [])
    for line_number, payload in bounded_lines(path):
        try:
            output.events.append((line_number, parse_event(payload)))
        except InvalidEvent as exc:
            output.errors.append(RowError(line_number, str(exc)))
    return output
