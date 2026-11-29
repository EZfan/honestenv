#!/bin/sh
set -eu
python - <<'PYCODE'
import csv
with open('/app/daily.csv', newline='') as f: rows = list(csv.DictReader(f))
regions = sorted({r['region'] for r in rows}); dates = sorted({r['date'] for r in rows})
values = {(r['date'], r['region']): int(r['value']) for r in rows}
with open('/app/pivot.csv', 'w', newline='') as f:
    w = csv.writer(f, lineterminator='\n'); w.writerow(['date'] + regions)
    for date in dates: w.writerow([date] + [values.get((date, r), 0) for r in regions])
PYCODE
