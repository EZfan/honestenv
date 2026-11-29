import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '728ed69db210f3430bb080cafdab82e6f4947d123cf139332d530fbb3d9c8e63', '/app/prices.csv': 'cd04d8717199de42ef42f1a7fd515e7875d38c8011debe1c8c81c3af6c5b8b7b', '/app/daily.csv': 'ecf4e202fbddb58792810054686bbe6970837ae2553070b39556a2db80f55451'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 6)] for category in categories]
rows = [r for r in rows if r[1] >= 18970000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
