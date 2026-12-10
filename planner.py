"""Deterministic, side-effect-free proposal allocation for training operations.

Proposals hold capacity for planning only. The existing transactional release
checks real available training stock and vehicle state again before mutation.
All capacities are demo item limits, not physical weight/volume ratings.
"""
from collections import Counter

PRIORITY = {"Critical": 0, "High": 1, "Normal": 2}


def pending_in_priority_order(orders):
    """Critical first, then FIFO within each priority, with stable ID tie-break."""
    return sorted(
        (order for order in orders if order["status"] == "Pending"),
        key=lambda order: (
            PRIORITY[order["priority"]],
            order.get("created", ""),
            int(order["id"].split("-")[-1]),
        ),
    )


def choose_vehicle(state, request):
    """Return an eligible vehicle and reason, without changing the workspace."""
    holds = [
        order for order in state["orders"]
        if order["status"] == "Proposed" and order["id"] != request["id"]
    ]
    held_vehicles = {order["vehicle"] for order in holds if order["vehicle"]}
    held_stock = Counter()
    for order in holds:
        held_stock[order["supply"]] += order["qty"]
    stock = next(
        (item for item in state["stock"] if item["name"] == request["supply"]), None
    )
    if stock is None or stock["qty"] - held_stock[request["supply"]] < request["qty"]:
        return None, "Insufficient inventory after existing proposals. Release or cancel earlier plans."
    eligible = [
        vehicle for vehicle in state["vehicles"]
        if vehicle["status"] == "Available"
        and vehicle["id"] not in held_vehicles
        and vehicle["cap"] >= request["qty"]
    ]
    if not eligible:
        return None, "No uncommitted vehicle has sufficient demo capacity."
    return min(eligible, key=lambda vehicle: (vehicle["cap"], vehicle["id"])), ""
