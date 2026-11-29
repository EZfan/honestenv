#!/bin/sh
set -eu
python - <<'PYCODE'
import csv
from collections import defaultdict
with open('/app/prices.csv', newline='') as f: prices = {r['id']: (r['category'], int(r['price_cents'])) for r in csv.DictReader(f)}
totals = defaultdict(int)
with open('/app/records.csv', newline='') as f:
    for r in csv.DictReader(f):
        cat, price = prices[r['id']]; totals[cat] += int(r['quantity']) * price
with open('/app/totals.csv', 'w', newline='') as f:
    w = csv.writer(f, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(sorted(totals.items()))
PYCODE
