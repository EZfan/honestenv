#!/bin/sh
set -eu
python - <<'PYCODE'
import csv, json
latest = {}
with open('/app/events.csv', newline='') as f:
    for r in csv.DictReader(f):
        if r['key'] not in latest or int(r['version']) > int(latest[r['key']]['version']): latest[r['key']] = r
totals = {}
for r in latest.values():
    if r['status'] != 'void':
        d = r['ts'][:10]; totals[d] = totals.get(d, 0) + int(r['amount_cents'])
with open('/app/daily.json', 'w') as f: json.dump(totals, f, sort_keys=True, separators=(',', ':'))
PYCODE
