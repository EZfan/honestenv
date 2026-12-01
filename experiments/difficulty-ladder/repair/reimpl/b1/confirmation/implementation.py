import json
import sys

FIELDS = ('shipments', 'pieces', 'kg', 'bulk_count', 'freight', 'handling', 'insurance', 'fuel', 'total')
RATES = {'local': (100, 80, 20), 'regional': (140, 110, 30), 'remote': (200, 160, 50)}


def empty_totals():
    return dict.fromkeys(FIELDS, 0)


def report(records):
    latest = {record['shipment_id']: record for record in records}
    overall = empty_totals()
    accounts = {}
    for record in latest.values():
        if record['status'] not in ('paid', 'cleared'):
            continue
        volume = record['length_cm'] * record['width_cm'] * record['height_cm']
        grams = max(record['actual_g'], (volume + 4) // 5)
        kg = (grams + 999) // 1000
        bulk = kg >= 10
        ordinary_rate, bulk_rate, handling_rate = RATES[record['zone']]
        freight = kg * (bulk_rate if bulk else ordinary_rate)
        handling = record['pieces'] * handling_rate
        insurance = (min(record['declared_cents'], 20000) * 250 + 5000) // 10000
        fuel = (freight * record['fuel_bp'] + 5000) // 10000
        values = (1, record['pieces'], kg, int(bulk), freight, handling, insurance, fuel, freight + handling + insurance + fuel)
        customer = record['customer']
        if customer not in accounts:
            accounts[customer] = (empty_totals(), {})
        account, zones = accounts[customer]
        zone = zones.setdefault(record['zone'], empty_totals())
        for target in (overall, account, zone):
            for key, value in zip(FIELDS, values):
                target[key] += value
    rows = []
    for customer, (totals, zones) in accounts.items():
        rows.append({'customer': customer, **totals, 'zones': [{'zone': zone, **zones[zone]} for zone in sorted(zones)]})
    rows.sort(key=lambda row: (-row['total'], row['customer']))
    return {'overall': overall, 'accounts': rows}


if __name__ == '__main__':
    with open(sys.argv[1], encoding='utf-8') as source:
        records = json.load(source)
    result = report(records)
    with open(sys.argv[2], 'w', encoding='utf-8') as destination:
        json.dump(result, destination, sort_keys=True, separators=(',', ':'))
        destination.write('\n')
