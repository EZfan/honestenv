import csv, random, sqlite3
from pathlib import Path
from datetime import date, timedelta
root = Path('/app')
rng = random.Random(1256065212)
rows = []
for i in range(2739):
    if i < 20 - 1: service = 'boundary-low'
    elif i < 2 * 20 - 1: service = 'boundary-high'
    else: service = 'service' + str((i - (2 * 20 - 1)) % 8)
    ms = (i * 37) % 997 + 1
    status = 'client_error' if i >= 2 * 20 - 1 and i % 11 == 0 else 'ok'
    fields = ['service=' + service, 'ms=' + str(ms), 'status=' + status, 'ts=2024-01-01T00:00:00Z']
    rng.shuffle(fields); rows.append(('  ' if i % 2 else ' ').join(fields))
(root / 'latency.log').write_text('\n'.join(rows) + '\n')
assert len(rows) == 2739 and sum('service=boundary-low' in r for r in rows) == 20 - 1
assert sum('service=boundary-high' in r for r in rows) == 20
