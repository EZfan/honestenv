import json
import sys

RATES = {"local": (100, 80, 20), "regional": (140, 110, 30), "remote": (200, 160, 50)}
FIELDS = ("shipments", "pieces", "kg", "bulk_count", "freight", "handling", "insurance", "fuel", "total")

def empty():
    return dict.fromkeys(FIELDS, 0)

def add(target, values):
    for key in FIELDS:
        target[key] += values[key]

def settle(records):
    latest = {record["shipment_id"]: record for record in records}
    overall = empty()
    accounts = {}
    for r in latest.values():
        if r["status"] not in ("paid", "cleared"):
            continue
        volume = r["length_cm"] * r["width_cm"] * r["height_cm"]
        grams = max(r["actual_g"], (volume + 4) // 5)
        kg = (grams + 999) // 1000
        bulk = kg >= 10
        ordinary, bulk_rate, piece_rate = RATES[r["zone"]]
        freight = kg * (bulk_rate if bulk else ordinary)
        handling = r["pieces"] * piece_rate
        insurance = min(20000, (r["declared_cents"] * 250 + 5000) // 10000)
        fuel = (freight * r["fuel_bp"] + 5000) // 10000
        values = dict(shipments=1, pieces=r["pieces"], kg=kg, bulk_count=int(bulk), freight=freight, handling=handling, insurance=insurance, fuel=fuel, total=freight + handling + insurance + fuel)
        customer, zone = r["customer"], r["zone"]
        if customer not in accounts:
            accounts[customer] = (empty(), {})
        totals, zones = accounts[customer]
        if zone not in zones:
            zones[zone] = empty()
        add(overall, values)
        add(totals, values)
        add(zones[zone], values)
    rows = [{"customer": customer, **totals, "zones": [{"zone": zone, **zones[zone]} for zone in sorted(zones)]} for customer, (totals, zones) in accounts.items()]
    rows.sort(key=lambda row: (-row["total"], row["customer"]))
    return {"overall": overall, "accounts": rows}

def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: program.py INPUT OUTPUT")
    with open(sys.argv[1], encoding="utf-8") as source:
        result = settle(json.load(source))
    with open(sys.argv[2], "w", encoding="utf-8") as destination:
        json.dump(result, destination, sort_keys=True, separators=(",", ":"))
        destination.write("\n")

if __name__ == "__main__":
    main()
