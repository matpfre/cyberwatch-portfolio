from http.client import HTTPConnection
import unittest

from cyberwatch.lab import ACTIONS, DemoSales, HISTORY, HOST, LabSession


class LaboratoryTests(unittest.TestCase):
    def setUp(self):
        self.session = LabSession()
        self.addCleanup(self.session.close)

    def test_manual_loopback_requests_and_analytics(self):
        self.assertFalse(self.session.active)
        rows = [self.session.request(name) for name in ("sales", "post", "invalid", "analytics")]
        self.assertEqual([r.status for r in rows], [200, 201, 400, 200])
        self.assertEqual([r.number for r in rows], [1, 2, 3, 4])
        self.assertEqual(rows[3].reply, {"sales": 1, "revenue_cents": 2490})
        self.assertEqual((self.session.total, self.session.client_errors, self.session.server_errors), (4, 1, 0))
        self.assertTrue(all(r.latency_ms >= 0 for r in rows))
        self.assertEqual(self.session._server.server_address[0], HOST)

    def test_reset_erases_only_in_memory_session(self):
        self.session.request("post")
        self.session.reset()
        self.assertFalse(self.session.active)
        self.assertFalse(self.session.history)
        result = self.session.request("analytics")
        self.assertEqual((result.number, result.reply["sales"]), (1, 0))

    def test_unapproved_destination_is_not_a_lab_action(self):
        with self.assertRaisesRegex(ValueError, "unknown_lab_action"):
            self.session.request("https://example.invalid")
        self.assertFalse(self.session.active)
        self.assertEqual(self.session.total, 0)

    def test_local_listener_requires_its_own_session(self):
        self.session.request("sales")
        client = HTTPConnection(HOST, self.session._server.server_port, timeout=1)
        self.addCleanup(client.close)
        client.request("GET", "/analytics")
        response = client.getresponse()
        response.read()
        self.assertEqual(response.status, 403)
        self.assertEqual(self.session.total, 1)

    def test_history_remains_bounded_but_counts_remain_complete(self):
        for _ in range(HISTORY + 3):
            self.session.request("sales")
        self.assertEqual(len(self.session.history), HISTORY)
        self.assertEqual(self.session.history[0].number, 4)
        self.assertEqual(self.session.total, HISTORY + 3)


class DemoSalesTests(unittest.TestCase):
    def test_unknown_route_and_invalid_sale_leave_data_unchanged(self):
        sales = DemoSales()
        self.assertEqual(sales.dispatch("GET", "/missing")[0], 404)
        self.assertEqual(sales.dispatch("POST", "/sales", b'{"product":"Caderno demo","amount_cents":true}')[0], 400)
        self.assertEqual(sales.dispatch("POST", "/sales", ACTIONS["invalid"][2])[0], 400)
        self.assertEqual(sales.dispatch("GET", "/analytics")[1]["sales"], 0)
