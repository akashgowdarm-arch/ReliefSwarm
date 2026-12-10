import json
import unittest
from unittest.mock import patch
import scenario_lab


class ScenarioLabTests(unittest.TestCase):
    def setUp(self):
        self.inputs = dict(scenario="compound", zone="Whitefield", supply="Medical kits",
                           priority="Critical", quantity=60)

    def test_baseline_same_demand(self):
        result = scenario_lab.preview(dict(self.inputs, scenario="baseline"))
        self.assertEqual(result["baseline"], result["experiment"])
        self.assertEqual(result["delta_planned"], 0)

    def test_compound_disruption_changes_outcome(self):
        result = scenario_lab.preview(self.inputs)
        self.assertLess(result["experiment"]["critical_planned"], result["baseline"]["critical_planned"])

    def test_flood_routes_are_explicitly_simulated(self):
        result = scenario_lab.preview(dict(self.inputs, scenario="flood"))
        rows = [r for r in result["experiment"]["requests"] if r["zone"] == "Whitefield" and r["outcome"] == "Proposed"]
        self.assertTrue(rows)
        self.assertTrue(all(r["corridor"] == "Alternate simulated corridor" for r in rows))

    def test_stock_and_fleet_invariants(self):
        for scenario in scenario_lab.SCENARIOS:
            result = scenario_lab.preview(dict(self.inputs, scenario=scenario))["experiment"]
            assigned = [r["vehicle"] for r in result["requests"] if r["outcome"] == "Proposed"]
            self.assertEqual(len(assigned), len(set(assigned)))
            for stock in result["stock"]:
                self.assertGreaterEqual(stock["remaining"], 0)
                self.assertEqual(stock["held"] + stock["remaining"], stock["available"])

    def test_deterministic_no_mutation(self):
        before = scenario_lab.SEED.read_bytes()
        first = scenario_lab.preview(self.inputs)
        self.assertEqual(first, scenario_lab.preview(self.inputs))
        self.assertEqual(scenario_lab.SEED.read_bytes(), before)

    def test_invalid_inputs(self):
        for key, value in [("quantity", True), ("quantity", 0), ("quantity", 1001), ("scenario", "unknown"), ("zone", "invalid"), ("supply", "invalid"), ("priority", "invalid")]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                scenario_lab.preview(dict(self.inputs, **{key: value}))

    def test_only_fictional_fields_exposed(self):
        with patch("server.connect", side_effect=AssertionError("live storage must not be read")):
            result = scenario_lab.preview(self.inputs)
        self.assertNotIn("tracking", json.dumps(result))
        self.assertNotIn("password", json.dumps(result))

if __name__ == "__main__":
    unittest.main()
