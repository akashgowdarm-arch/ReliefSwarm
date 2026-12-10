"""Public, isolated what-if experiment using fictional seed data only.

The real training workspace is never read or written by this module. Capacity
is in demo units; route labels are simulated corridors, not navigation advice.
"""
import copy
import json
from collections import Counter
from pathlib import Path

from planner import choose_vehicle, pending_in_priority_order

SEED = Path(__file__).with_name("seed.json")
SCENARIOS = {
    "baseline": "Baseline",
    "flood": "Simulated Whitefield corridor closure",
    "fleet": "Medical van unavailable",
    "shortage": "Medical kit stock halved",
    "compound": "Combined corridor, fleet and stock disruption",
}
ZONES = ("Hebbal", "Whitefield", "Silk Board", "JP Nagar")
SUPPLIES = ("Drinking water", "Food kits", "Medical kits", "Blankets", "Hygiene kits")
PRIORITIES = ("Critical", "High", "Normal")


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Enter valid experiment inputs.")
    scenario = data.get("scenario")
    zone = data.get("zone")
    supply = data.get("supply")
    priority = data.get("priority")
    qty = data.get("quantity")
    if scenario not in SCENARIOS or zone not in ZONES or supply not in SUPPLIES or priority not in PRIORITIES:
        raise ValueError("Choose a supported scenario, zone, supply and priority.")
    if type(qty) is not int or not 1 <= qty <= 1000:
        raise ValueError("Quantity must be a whole number from 1 to 1000.")
    return scenario, zone, supply, priority, qty


def evaluate(original, scenario):
    state = copy.deepcopy(original)
    if scenario in ("flood", "compound"):
        state["blocked"] = True
    if scenario in ("fleet", "compound"):
        next(v for v in state["vehicles"] if v["id"] == "V-03")["status"] = "Unavailable"
    if scenario in ("shortage", "compound"):
        item = next(s for s in state["stock"] if s["name"] == "Medical kits")
        item["qty"] //= 2
    results = []
    for request in pending_in_priority_order(state["orders"]):
        vehicle, reason = choose_vehicle(state, request)
        item = next(s for s in state["stock"] if s["name"] == request["supply"])
        entry = {k: request[k] for k in ("id", "zone", "supply", "qty", "priority")}
        entry["hub"] = item["hub"]
        entry["unit"] = item["unit"]
        if vehicle:
            alternate = state["blocked"] and request["zone"] == "Whitefield"
            request.update(status="Proposed", vehicle=vehicle["id"])
            entry.update(
                outcome="Proposed",
                vehicle=vehicle["id"],
                corridor="Alternate simulated corridor" if alternate else "Primary simulated corridor",
                reason=f"Stock within planning limit; best-fit uncommitted vehicle ({vehicle['cap']} demo units)."
                       + (" Primary corridor flagged; alternate requires human review." if alternate else ""),
            )
        else:
            entry.update(outcome="Waiting", vehicle=None, corridor=None, reason=reason)
        results.append(entry)
    proposed = [r for r in results if r["outcome"] == "Proposed"]
    holds = Counter()
    for row in proposed:
        holds[row["supply"]] += row["qty"]
    return {
        "requests": results,
        "planned": len(proposed),
        "waiting": len(results) - len(proposed),
        "critical_total": sum(r["priority"] == "Critical" for r in results),
        "critical_planned": sum(r["priority"] == "Critical" for r in proposed),
        "vehicles_used": len({r["vehicle"] for r in proposed}),
        "stock": [{"name": s["name"], "unit": s["unit"], "available": s["qty"],
                   "held": holds[s["name"]], "remaining": s["qty"] - holds[s["name"]]}
                  for s in state["stock"]],
    }


def preview(data):
    scenario, zone, supply, priority, qty = validate(data)
    state = json.loads(SEED.read_text(encoding="utf-8"))
    state["orders"].append(dict(id="RS-105", zone=zone, supply=supply, qty=qty,
                                priority=priority, status="Pending", vehicle="",
                                route="", created="9999-12-31"))
    baseline = evaluate(state, "baseline")
    stressed = evaluate(state, scenario)
    return {
        "mode": "isolated fictional training experiment",
        "scenario": SCENARIOS[scenario],
        "baseline": baseline,
        "experiment": stressed,
        "delta_planned": stressed["planned"] - baseline["planned"],
        "delta_critical": stressed["critical_planned"] - baseline["critical_planned"],
        "assumptions": [
            "Fixed fictional seed, plus one user-defined request. No live records or external API calls.",
            "Critical before High before Normal; oldest first within a priority.",
            "One active or proposed mission per vehicle; supply holds do not deduct physical stock.",
            "Vehicle capacity is a demo item limit, not a verified weight or volume rating.",
            "Simulated corridors are not verified road routes. No dispatch or database change occurs.",
        ],
    }
