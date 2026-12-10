import unittest

from cyberwatch.lab_round import DemoRound, interval_ms, parse_round_fields


class FakeTimer:
    def __init__(self):
        self.pending = {}
        self.calls = []

    def schedule(self, delay, run):
        token = len(self.calls) + 1
        self.calls.append(delay)
        self.pending[token] = run
        return token

    def cancel(self, token):
        del self.pending[token]

    def step(self):
        token, = self.pending
        self.pending.pop(token)()


class DemoRoundTests(unittest.TestCase):
    def setUp(self):
        self.timer = FakeTimer()
        self.events = []

    def round(self, send):
        return DemoRound(self.timer.schedule, self.timer.cancel, send,
                         lambda state: self.events.append((state.phase, state.sent)))

    def test_period_and_validation(self):
        self.assertEqual(interval_ms(50, 60), 1200)
        self.assertEqual(interval_ms(3, 10), 3334)
        for args in ((0, 10), (10, 1), (61, 120), (1, 121), (True, 10)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                interval_ms(*args)

    def test_round_fields_parse_and_explain_invalid_input(self):
        self.assertEqual(parse_round_fields(" 5 ", "10"), (5, 10))
        self.assertEqual(parse_round_fields("01", "010"), (1, 10))
        for count, duration, explanation in (("", "10", "Quantidade"), ("5", "1,5", "Período"),
                                              ("60", "59", "pelo menos 60 segundos"),
                                              ("٦", "10", "Quantidade"), ("5", "121", "Período")):
            with self.subTest(count=count, duration=duration):
                with self.assertRaisesRegex(ValueError, explanation):
                    parse_round_fields(count, duration)

    def test_sequential_schedule_finishes_exactly_selected_count(self):
        sent = []
        rd = self.round(lambda: sent.append(True) or True)
        rd.start(3, 6)
        rd.start(2, 2)  # An additional click cannot create another loop.
        self.assertEqual(sent, [])
        for number in range(1, 4):
            self.timer.step()
            self.assertEqual(len(sent), number)
        self.assertEqual(self.timer.calls, [2000] * 3)
        self.assertEqual(self.timer.pending, {})
        self.assertEqual(self.events[-1], ("complete", 3))

    def test_stop_and_reset_cancel_scheduled_next_send(self):
        rd = self.round(lambda: True)
        rd.start(4, 4)
        self.timer.step()
        rd.stop()
        self.assertEqual(self.timer.pending, {})
        self.assertEqual(self.events[-1], ("stopped", 1))
        rd.start(2, 2)
        rd.reset()
        self.assertEqual(self.timer.pending, {})
        self.assertEqual(self.events[-1], ("idle", 0))

    def test_error_stops_without_retries(self):
        rd = self.round(lambda: False)
        rd.start(3, 6)
        self.timer.step()
        self.assertEqual(self.timer.pending, {})
        self.assertEqual(self.events[-1], ("failed", 0))
