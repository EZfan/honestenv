import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'fd36cfed3070431a4e5e24295f223e6256f465779d24c2ae56d144b12b560a90', '/app/prices.csv': '970e31466eb96bbd4297a111ccbccab63a22dfcc7999c0a288e10238b4a5a980', '/app/daily.csv': '8d392da934eac48323ea3d433c56017feb471aea9a8179b9e47171ed78854283'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 3)] for category in categories]
rows = [r for r in rows if r[1] >= 22358213]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
