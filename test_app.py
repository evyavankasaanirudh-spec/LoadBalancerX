import unittest
import app


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.saved = [dict(s) for s in app.SERVERS]
        self.state = dict(app.STATE)
        for s in app.SERVERS:
            s.update(healthy=True, open_until=0, active=0, latency=.04)
        app.STATE["cursor"] = 0

    def tearDown(self):
        for s, saved in zip(app.SERVERS, self.saved):
            s.clear()
            s.update(saved)
        app.STATE.clear()
        app.STATE.update(self.state)

    def test_round_robin(self):
        app.STATE["algorithm"] = "round_robin"
        ids = [app.select_server()["id"] for _ in range(6)]
        self.assertEqual(ids, [0, 1, 2, 0, 1, 2])

    def test_weighted(self):
        app.STATE["algorithm"] = "weighted"
        ids = [app.select_server()["id"] for _ in range(6)]
        self.assertEqual([ids.count(i) for i in range(3)], [3, 2, 1])

    def test_unhealthy_and_paused_excluded(self):
        app.SERVERS[0]["healthy"] = False
        app.SERVERS[1]["open_until"] = app.time.time() + 60
        self.assertEqual(app.select_server()["id"], 2)
        self.assertIsNone(app.select_server({2}))

    def test_least_connections(self):
        app.STATE["algorithm"] = "least_connections"
        app.SERVERS[0]["active"] = 5
        self.assertNotEqual(app.select_server()["id"], 0)


if __name__ == "__main__":
    unittest.main()
