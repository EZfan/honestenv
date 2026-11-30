#!/bin/sh
set -eu
python - <<'PYCODE'
import csv, json
with open('/app/customers.csv', newline='') as f: customers = {r['customer_key'].strip().casefold(): r['region'] for r in csv.DictReader(f)}
regions, orphan_keys, orphans = {}, set(), 0
with open('/app/orders.csv', newline='') as f:
    for r in csv.DictReader(f):
        key = r['customer_key'].strip().casefold()
        if key not in customers: orphans += 1; orphan_keys.add(key); continue
        region = customers[key]; item = regions.setdefault(region, {'region': region, 'orders': 0, 'total_cents': 0})
        item['orders'] += 1; item['total_cents'] += int(r['amount_cents'])
result = {'regions': [regions[r] for r in sorted(regions)], 'orphans': orphans, 'orphan_keys': sorted(orphan_keys)}
with open('/app/report.json', 'w') as f: json.dump(result, f, ensure_ascii=True, separators=(',', ':'))
PYCODE
