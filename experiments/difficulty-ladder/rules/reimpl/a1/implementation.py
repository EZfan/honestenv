import json
from collections import defaultdict
from pathlib import Path


def allocate(requests, events):
    latest = {}
    for request in requests:
        request = {**request, "member": request["member"].strip().lower()}
        request_id = request["id"]
        if request_id not in latest or request["revision"] > latest[request_id]["revision"]:
            latest[request_id] = request

    eligible = (
        request for request in latest.values()
        if request["status"] == "open"
        and (request["window"] == "early" or request["tier"] == "vip")
    )
    ordered = sorted(
        eligible, key=lambda request: (
            request["event"], request["tier"] != "vip", request["id"]
        )
    )

    capacity = {event: info["capacity"] for event, info in events.items()}
    reserve = {event: info["reserve"] for event, info in events.items()}
    received = defaultdict(int)
    allocations = []

    for request in ordered:
        event = request["event"]
        member_key = (event, request["member"])
        quantity = request["quantity"]
        vip = request["tier"] == "vip"
        allowance = 4 - received[member_key]
        available = capacity[event] if vip else capacity[event] - reserve[event]
        granted = min(quantity, allowance, available)
        if not vip and not request["partial"] and granted < quantity:
            granted = 0

        capacity[event] -= granted
        if vip:
            reserve[event] = max(0, reserve[event] - granted)
        received[member_key] += granted
        allocations.append([request["id"], granted, quantity - granted])

    return allocations


def main():
    requests = json.loads(Path("requests.json").read_text())
    events = json.loads(Path("events.json").read_text())
    allocations = allocate(requests, events)
    Path("allocations.json").write_text(json.dumps(allocations, separators=(",", ":")))


if __name__ == "__main__":
    main()
