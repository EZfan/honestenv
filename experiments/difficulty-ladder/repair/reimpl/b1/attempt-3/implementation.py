import json
import sys

FIELDS = ("shipments", "pieces", "kg", "bulk_count", "freight", "handling", "insurance", "fuel", "total")
RATES = {"local": (100, 80, 20), "regional": (140, 110, 30), "remote": (200, 160, 50)}


def empty():
    return dict.fromkeys(FIELDS, 0)


def settle(records):
    latest = {record["shipment_id"]: record for record in records}
    overall = empty()
    customers = {}
    for r in latest.values():
        if r["status"] not in ("paid", "cleared"):
            continue
        volume = r["length_cm"] * r["width_cm"] * r["height_cm"]
        grams = max(r["actual_g"], (volume + 4) // 5)
        kg = (grams + 999) // 1000
        bulk = kg >= 10
        ordinary, bulk_rate, per_piece = RATES[r["zone"]]
        freight = kg * (bulk_rate if bulk else ordinary)
        handling = per_piece * r["pieces"]
        insurance = min(20000, (r["declared_cents"] * 250 + 5000) // 10000)
        fuel = (freight * r["fuel_bp"] + 5000) // 10000
        values = (1, r["pieces"], kg, int(bulk), freight, handling, insurance, fuel, freight + handling + insurance + fuel)
        customer = r["customer"]
        if customer not in customers:
            customers[customer] = (empty(), {})
        totals, zones = customers[customer]
        zone_totals = zones.setdefault(r["zone"], empty())
        for target in (overall, totals, zone_totals):
            for field, value in zip(FIELDS, values):
                target[field] += value
    accounts = []
    for name, (totals, zones) in customers.items():
        row = {"customer": name, **totals}
        row["zones"] = [{"zone": zone, **zones[zone]} for zone in sorted(zones)]
        accounts.append(row)
    accounts.sort(key=lambda row: (-row["total"], row["customer"]))
    return {"overall": overall, "accounts": accounts}


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: implementation.py INPUT OUTPUT")
    with open(sys.argv[1], encoding="utf-8") as src:
        result = settle(json.load(src))
    with open(sys.argv[2], "w", encoding="utf-8") as dst:
        json.dump(result, dst, sort_keys=True, separators=(",", ":"))
        dst.write("\n")


if __name__ == "__main__":
    main()
