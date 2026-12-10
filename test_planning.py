import copy
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import contextmanager
import planner
import server
import upgrade


class PlanningTests(unittest.TestCase):
    def setUp(self):
        self.state = json.loads((Path(__file__).parent / "seed.json").read_text())
        self.state["log"] = []

    def request(self, qty=20, priority="Critical", supply="Medical kits"):
        return server.create(self.state, dict(zone="Whitefield", supply=supply,
                                              qty=qty, priority=priority), "Test")

    def test_priority_fifo_and_stable_tie_break(self):
        first = self.request(priority="High")
        second = self.request(priority="High")
        first["created"] = second["created"] = "2026-01-01T00:00:00Z"
        critical = self.request(priority="Critical")
        ids = [o["id"] for o in planner.pending_in_priority_order(self.state["orders"])]
        self.assertLess(ids.index(critical["id"]), ids.index(first["id"]))
        self.assertLess(ids.index(first["id"]), ids.index(second["id"]))

    def test_planner_is_pure_and_best_fit(self):
        order = self.request()
        before = copy.deepcopy(self.state)
        vehicle, reason = planner.choose_vehicle(self.state, order)
        self.assertEqual(vehicle["id"], "V-03")
        self.assertEqual(reason, "")
        self.assertEqual(self.state, before)

    def test_no_duplicate_vehicle_proposals(self):
        a, b = self.request(), self.request()
        server.plan(self.state, a)
        server.plan(self.state, b)
        self.assertNotEqual(a["vehicle"], b["vehicle"])

    def test_no_inventory_overcommit(self):
        a, b = self.request(qty=80), self.request(qty=80)
        server.plan(self.state, a)
        with self.assertRaises(server.Problem):
            server.plan(self.state, b)
        self.assertEqual(b["status"], "Pending")
        self.assertEqual(server.stock(self.state, a)["qty"], 120)

    def test_cancel_releases_planning_hold(self):
        a, b = self.request(qty=80), self.request(qty=80)
        server.plan(self.state, a)
        server.mutate(self.state, {"action":"cancel","id":a["id"]})
        server.plan(self.state, b)
        self.assertEqual(b["status"], "Proposed")

    def test_release_checks_again_and_no_negative_stock(self):
        order = self.request(qty=80)
        server.plan(self.state, order)
        item = server.stock(self.state, order)
        item["qty"] = 10
        with self.assertRaises(server.Problem):
            server.mutate(self.state, {"action":"release","id":order["id"]})
        self.assertEqual(item["qty"], 10)
        self.assertEqual(order["status"], "Proposed")

    def test_auto_planning_does_not_duplicate_resources(self):
        self.request(qty=40)
        self.request(qty=40)
        server.mutate(self.state, {"action":"auto"})
        proposals = [o for o in self.state["orders"] if o["status"] == "Proposed"]
        self.assertTrue(proposals)
        self.assertEqual(len({o["vehicle"] for o in proposals}), len(proposals))
        for item in self.state["stock"]:
            self.assertLessEqual(sum(o["qty"] for o in proposals if o["supply"] == item["name"]), item["qty"])

    def test_log_retention(self):
        for n in range(550):
            server.log(self.state, "Test", str(n))
        self.assertEqual(len(self.state["log"]), 500)
        self.assertEqual(self.state["log"][0]["msg"], "549")


class ProviderIsolationTests(unittest.TestCase):
    def test_weather_network_outside_database_context(self):
        active = False
        @contextmanager
        def connection():
            nonlocal active
            active = True
            try:
                yield object()
            finally:
                active = False
        def weather():
            self.assertFalse(active)
            return {"status":"unavailable","zones":[]}
        handler = object.__new__(upgrade.Handler)
        with patch.object(server,"connect",connection), patch.object(handler,"session",return_value="operator"), patch.object(handler,"response") as response, patch.object(upgrade.live,"weather",side_effect=weather):
            handler.live_provider_request("/api/live/weather","GET",{})
            response.assert_called_once_with(200,{"status":"unavailable","zones":[]})

    def test_provider_requires_correct_method(self):
        handler = object.__new__(upgrade.Handler)
        with self.assertRaises(server.Problem) as error:
            handler.live_provider_request("/api/live/weather","POST",{})
        self.assertEqual(error.exception.status,405)


if __name__ == "__main__":
    unittest.main()
