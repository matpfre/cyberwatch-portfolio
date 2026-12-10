"""Bounded interactive demonstration timing; no network or addresses in this module."""

MAX_COUNT = 60
MAX_SECONDS = 120


def interval_ms(count: int, seconds: int) -> int:
    if type(count) is not int or type(seconds) is not int:
        raise ValueError("invalid_round")
    if not (1 <= count <= MAX_COUNT and 1 <= seconds <= MAX_SECONDS and count <= seconds):
        raise ValueError("invalid_round")
    return (seconds * 1000 + count - 1) // count


def parse_round_fields(count_text: str, seconds_text: str) -> tuple[int, int]:
    count_text, seconds_text = count_text.strip(), seconds_text.strip()
    if not (1 <= len(count_text) <= 2 and count_text.isascii() and count_text.isdecimal()
            and 1 <= int(count_text) <= MAX_COUNT):
        raise ValueError("Quantidade: digite um número inteiro entre 1 e 60.")
    if not (1 <= len(seconds_text) <= 3 and seconds_text.isascii() and seconds_text.isdecimal()
            and 1 <= int(seconds_text) <= MAX_SECONDS):
        raise ValueError("Período: digite de 1 a 120 segundos.")
    count, seconds = int(count_text), int(seconds_text)
    if count > seconds:
        raise ValueError(
            f"Para {count} consultas, informe pelo menos {count} segundos (máximo de 1 por segundo)."
        )
    return count, seconds


class DemoRound:
    """Schedule at most one delayed callback; never catch up with a batch of callbacks."""

    def __init__(self, schedule, cancel, send, changed):
        self.schedule, self.cancel, self.send, self.changed = schedule, cancel, send, changed
        self.pending = None
        self.gap = self.total = self.sent = 0
        self.phase = "idle"

    def start(self, count: int, seconds: int) -> None:
        if self.phase == "running":
            return
        self.gap = interval_ms(count, seconds)
        self.total, self.sent, self.phase = count, 0, "running"
        self.pending = self.schedule(self.gap, self._tick)
        self.changed(self)

    def _tick(self):
        self.pending = None
        if self.phase != "running":
            return
        if not self.send():
            self.phase = "failed"
        else:
            self.sent += 1
            if self.sent == self.total:
                self.phase = "complete"
            else:
                self.pending = self.schedule(self.gap, self._tick)
        self.changed(self)

    def stop(self, notify=True):
        if self.pending is not None:
            self.cancel(self.pending)
            self.pending = None
        if self.phase == "running":
            self.phase = "stopped"
        if notify:
            self.changed(self)

    def reset(self):
        self.stop(notify=False)
        self.phase = "idle"
        self.total = self.sent = 0
        self.changed(self)
