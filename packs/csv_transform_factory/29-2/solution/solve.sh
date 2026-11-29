#!/bin/sh
set -eu
python - <<'PYCODE'
import csv
with open('/app/prices.csv', newline='') as f: prices = {r['id']: (r['category'], int(r['price_cents'])) for r in csv.DictReader(f)}
totals = {category: 0 for category, _ in prices.values()}
with open('/app/records.csv', newline='') as f:
    for r in csv.DictReader(f):
        if int(r['quantity']) >= 10:
            cat, price = prices[r['id']]; totals[cat] += int(r['quantity']) * price
with open('/app/totals.csv', 'w', newline='') as f:
    w = csv.writer(f, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows((c, v) for c, v in sorted(totals.items()) if v >= 29630000)
PYCODE
