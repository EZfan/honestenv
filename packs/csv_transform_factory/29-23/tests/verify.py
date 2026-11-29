import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '63cf4096a1e0192c7199d7575a2bb90a82e5ff857d95dcc5f83973427c32b28a', '/app/prices.csv': '285942a087d1107901084e7b65f9c5af84f3e1bffdc192d629ebe405cf588156', '/app/daily.csv': 'e67330510d4b57b9c7247489e6ff20f2518c083a952e95b75e911f487011713e'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 4)] for category in categories]
rows = [r for r in rows if r[1] >= 47930000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
