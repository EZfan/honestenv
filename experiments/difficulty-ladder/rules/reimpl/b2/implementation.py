import json
from collections import defaultdict
from pathlib import Path


def read(name):
    return json.loads(Path(name).read_text())


def reconcile(stock, aliases, movements):
    quantities = {}
    capacities = {}
    reserves = {}
    for record in stock:
        key = (record["warehouse"], record["sku"])
        quantities[key] = record["quantity"]
        capacities[key] = record["capacity"]
        reserves[key] = record["reserve"]

    latest = {}
    for m in movements:
        m = dict(m)
        m["sku"] = aliases.get(m["sku"], m["sku"])
        for field in ("warehouse", "destination"):
            m[field] = m[field].strip().lower()
        if m["id"] not in latest or m["revision"] > latest[m["id"]]["revision"]:
            latest[m["id"]] = m

    kinds = {kind: i for i, kind in enumerate(
        ("receipt", "sale", "return", "transfer", "correction")
    )}
    ordered = sorted(
        (m for m in latest.values()
         if not m["void"] or (m["urgent"] and m["kind"] == "correction")),
        key=lambda m: (m["day"], kinds[m["kind"]], not m["urgent"], m["id"]),
    )
    quota_used = defaultdict(int)
    sales = {}
    returned = defaultdict(int)
    rows = []

    for m in ordered:
        key = (m["warehouse"], m["sku"])
        quantity = quantities[key]
        capacity = capacities[key]
        free = max(0, capacity - quantity)
        requested = m["quantity"]
        urgent = m["urgent"]
        premium = m["premium"]
        kind = m["kind"]
        accepted = 0

        if kind == "receipt":
            if m["damaged"] and not urgent:
                requested //= 2
            accepted = min(requested, free)
            quantities[key] += accepted

        elif kind == "sale":
            available = max(0, quantity - (0 if premium else reserves[key]))
            quota_key = (m["customer"], m["sku"], m["day"])
            remaining = max(0, (12 if premium else 8) - quota_used[quota_key])
            accepted = min(requested, available, remaining)
            if accepted < requested and not (urgent or premium):
                accepted = 0
            quantities[key] -= accepted
            quota_used[quota_key] += accepted
            sales[m["id"]] = (key, m["customer"], m["day"], premium, accepted)

        elif kind == "return":
            reference = m["reference"]
            if reference in sales:
                sale_key, customer, day, sale_premium, sold = sales[reference]
                if (key == sale_key and m["customer"] == customer
                        and 0 <= m["day"] - day <= (14 if sale_premium else 7)):
                    accepted = min(requested, sold - returned[reference])
                    if not m["damaged"]:
                        accepted = min(accepted, free)
                        quantities[key] += accepted
                    returned[reference] += accepted

        elif kind == "transfer":
            destination = (m["destination"], m["sku"])
            if destination != key:
                available = max(0, quantity - (0 if urgent else reserves[key]))
                destination_free = max(0, capacities[destination] - quantities[destination])
                accepted = min(requested, available, destination_free)
                if accepted < requested and not urgent:
                    accepted = 0
                quantities[key] -= accepted
                quantities[destination] += accepted

        elif kind == "correction":
            if requested > 0:
                accepted = min(requested, max(0, capacity + (2 if urgent else 0) - quantity))
            elif requested < 0:
                accepted = max(requested, -quantity)
            quantities[key] += accepted

        rows.append([m["id"], accepted])

    return {
        "movements": rows,
        "stock": [[warehouse, sku, quantities[warehouse, sku]]
                  for warehouse, sku in sorted(quantities)],
    }


if __name__ == "__main__":
    ledger = reconcile(read("stock.json"), read("aliases.json"), read("movements.json"))
    Path("ledger.json").write_text(json.dumps(ledger, separators=(",", ":")))
