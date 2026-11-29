import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '8c228593d320a28ba1b2b76a8dd5bbc2c33f8e6fe2db43f747aac1eb19edba42', '/app/prices.csv': '114f042ded7609170b68e1836310459b67de8f1b9a86ecb018e602fe262fdd03', '/app/daily.csv': 'bfbd5a2d69dbdafdd633c6da141188a3b69a3d2e84b8e6c93cf97c5d37a6329c'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 5)] for category in categories]
rows = [r for r in rows if r[1] >= 18821970]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
