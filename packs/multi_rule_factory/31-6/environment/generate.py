import csv, random, sqlite3
from pathlib import Path
from datetime import date, timedelta
root = Path('/app')
rng = random.Random(1256065212)
rows = []
for i in range(2739):
    if i < 20 - 1: service = 'boundary-low'
    elif i < 2 * 20 - 1: service = 'boundary-high'
    else: service = 'sérvice' + str((i - (2 * 20 - 1)) % 8)
    ms = (i * 37) % 997 + 1 + 1256065212 % 10000
    status = 'client_error' if i >= 2 * 20 - 1 and i % 11 == 0 else 'ok'
    if i == 2 * 20 - 1: service, ms, status = 'boundary-high', 999999, 'client_error'
    fields = ['service=' + service, 'ms=' + str(ms), 'status=' + status, 'ts=2024-01-01T00:00:00Z']
    rng.shuffle(fields); rows.append(('  ' if i % 2 else ' ').join(fields))
(root / 'latency.log').write_text('\n'.join(rows) + '\n')
assert len(rows) == 2739 and sum('service=boundary-low' in r for r in rows) == 20 - 1
assert sum('service=boundary-high' in r and 'status=ok' in r for r in rows) == 20
assert sum('service=boundary-high' in r and 'status=client_error' in r and 'ms=999999' in r for r in rows) == 1
from math import ceil
parsed = [dict(field.split('=', 1) for field in row.split()) for row in rows]
low = [r for r in parsed if r['service'] == 'boundary-low' and r['status'] != 'client_error']
high = [r for r in parsed if r['service'] == 'boundary-high']
assert len(low) == 20 - 1 and len(high) == 20 + 1
kept = sorted(int(r['ms']) for r in high if r['status'] != 'client_error')
all_values = sorted(int(r['ms']) for r in high)
assert kept[ceil(.95 * len(kept)) - 1] != all_values[ceil(.95 * len(all_values)) - 1]
