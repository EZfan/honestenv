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
    for record in latest.values():
        if record["status"] not in ("paid", "cleared"):
            continue
        volume = record["length_cm"] * record["width_cm"] * record["height_cm"]
        grams = max(record["actual_g"], (volume + 4) // 5)
        kg = (grams + 999) // 1000
        bulk = kg >= 10
        ordinary, bulk_rate, handling_rate = RATES[record["zone"]]
        freight = kg * (bulk_rate if bulk else ordinary)
        handling = record["pieces"] * handling_rate
        insurance = min(20000, (record["declared_cents"] * 250 + 5000) // 10000)
        fuel = (freight * record["fuel_bp"] + 5000) // 10000
        values = {"shipments": 1, "pieces": record["pieces"], "kg": kg,
                  "bulk_count": int(bulk), "freight": freight, "handling": handling,
                  "insurance": insurance, "fuel": fuel,
                  "total": freight + handling + insurance + fuel}
        account = accounts.setdefault(record["customer"], (empty(), {}))
        zone = account[1].setdefault(record["zone"], empty())
        add(overall, values)
        add(account[0], values)
        add(zone, values)
    rows = []
    for customer, (totals, zones) in accounts.items():
        rows.append({"customer": customer, **totals,
                     "zones": [{"zone": name, **zones[name]} for name in sorted(zones)]})
    rows.sort(key=lambda row: (-row["total"], row["customer"]))
    return {"overall": overall, "accounts": rows}


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: implementation.py INPUT OUTPUT")
    with open(sys.argv[1], encoding="utf-8") as stream:
        records = json.load(stream)
    result = settle(records)
    with open(sys.argv[2], "w", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, separators=(",", ":"))
        stream.write("\n")


if __name__ == "__main__":
    main()
