import csv, random, sqlite3
from pathlib import Path
from datetime import date, timedelta
root = Path('/app')
rng = random.Random(2040683902)
rows = []
for i in range(2457):
    key = 'key' + str(i // 2)
    version = '9' if i % 2 == 0 else '10'
    rows.append([i + 1, key, version, 'void' if i % 6 == 3 else 'ok', (i % 101) - 50, '2024-01-' + str(3 + (i // 2) % 14).zfill(2) + 'T12:00:00Z'])
rows[1][3:] = ['ok', 0, '2024-02-01T12:00:00Z']
rows[2][-1] = rows[3][-1] = '2024-02-02T12:00:00Z'
with (root / 'events.csv').open('w', newline='') as f:
    w = csv.writer(f, lineterminator='\n'); w.writerow(['event_id','key','version','status','amount_cents','ts']); w.writerows(rows)
assert len(rows) == 2457 and rows[0][2] == '9' and rows[1][2] == '10' and max('9','10') != str(max(9,10))
assert rows[3][2:4] == ['10', 'void'] and rows[1][3:5] == ['ok', 0]
