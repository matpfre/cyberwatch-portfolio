from unittest import TestCase

from cyberwatch.http_replay import INTERVAL_MS, Replay


class ReplayTests(TestCase):
    def setUp(self):
        self.callbacks = {}
        self.serial = 0
        self.changes = []
        self.replay = Replay(4, self.schedule, self.callbacks.pop, self.changed)

    def schedule(self, delay, fn):
        self.assertEqual(delay, INTERVAL_MS)
        self.assertEqual(self.callbacks, {}, "cannot stack timers")
        self.serial += 1
        self.callbacks[self.serial] = fn
        return self.serial

    def changed(self):
        self.changes.append((self.replay.phase, self.replay.shown))

    def tick(self):
        _, fn = self.callbacks.popitem()
        fn()

    def test_play_pause_resume_and_finish(self):
        self.replay.play()
        self.replay.play()
        self.tick()
        self.replay.pause()
        self.assertEqual(self.callbacks, {})
        self.assertEqual(self.changes[-1], ("paused", 2))
        self.replay.play()
        self.assertEqual(self.changes[-1], ("playing", 2))
        self.tick()
        self.tick()
        self.assertEqual(self.changes[-1], ("finished", 4))
        self.assertEqual(self.callbacks, {})
        self.replay.play()
        self.assertEqual(self.changes[-1], ("playing", 1))

    def test_manual_step_replaces_timer_and_advances_once(self):
        self.replay.step()
        self.assertEqual(self.changes[-1], ("paused", 1))
        self.assertEqual(self.callbacks, {})
        self.replay.play()
        self.replay.step()
        self.assertEqual(self.callbacks, {})
        self.replay.step()
        self.replay.step()
        self.assertEqual(self.changes, [
            ("paused", 1), ("playing", 1), ("paused", 2), ("paused", 3), ("finished", 4),
        ])
        self.assertEqual(self.callbacks, {})

    def test_case_change_and_close_cancel_all_callbacks(self):
        self.replay.play()
        self.tick()
        self.replay.reset(3)
        self.assertEqual((self.replay.phase, self.replay.shown), ("overview", 3))
        self.assertEqual(self.callbacks, {})
        self.replay.play()
        self.replay.close()
        self.replay.close()
        self.assertEqual(self.callbacks, {})
