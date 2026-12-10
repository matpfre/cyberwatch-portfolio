"""Bounded playback of observations already in memory."""

INTERVAL_MS = 1000


class Replay:
    """Advance one labeled minute at a time, with at most one timer."""

    def __init__(self, length, schedule, cancel, changed):
        self._schedule, self._cancel, self._changed = schedule, cancel, changed
        self._pending = None
        self.reset(length)

    def reset(self, length):
        if length < 1:
            raise ValueError("Replay needs at least one observation")
        self.close()
        self.length = self.shown = length
        self.phase = "overview"

    def play(self):
        if self.phase == "playing":
            return
        if self.phase != "paused":
            self.shown = 1
        self.phase = "playing" if self.shown < self.length else "finished"
        self._arm()
        self._changed()

    def pause(self):
        if self.phase == "playing":
            self.close()
            self.phase = "paused"
            self._changed()

    def step(self):
        self.close()
        self.shown = 1 if self.phase in {"overview", "finished"} else self.shown + 1
        self.phase = "paused" if self.shown < self.length else "finished"
        self._changed()

    def close(self):
        if self._pending is not None:
            self._cancel(self._pending)
            self._pending = None

    def _arm(self):
        if self.phase == "playing":
            self._pending = self._schedule(INTERVAL_MS, self._tick)

    def _tick(self):
        self._pending = None
        self.shown += 1
        if self.shown == self.length:
            self.phase = "finished"
        self._arm()
        self._changed()
