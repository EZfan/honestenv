#!/bin/sh
set -eu
python - <<'PYCODE'
import csv, sqlite3
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
db = sqlite3.connect('/app/company.db')
rows = db.execute('SELECT id, department, sales, hire_date FROM employees').fetchall()
cutoff = date.fromisoformat(max(r[3] for r in rows)) - timedelta(days=21)
groups = {}
for ident, department, sales, day in rows:
    if date.fromisoformat(day) < cutoff:
        groups.setdefault(department, []).append((ident, Decimal(str(sales)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP), day))
with open('/app/top.csv', 'w', newline='') as f:
    w = csv.writer(f, lineterminator='\n'); w.writerow(['department','rank','employee_id','sales'])
    for department, group in sorted(groups.items()):
        if len(group) >= 11:
            for rank, (ident, sales, day) in enumerate(sorted(group, key=lambda x: (-x[1], x[2], x[0]))[:3], 1):
                w.writerow([department, rank, ident, format(sales, '.2f')])
PYCODE
