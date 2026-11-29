import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '617997dc461395e3d8d5bcfb992bacb9eca40f2429455d6f6899d1e7ec16c3f7', '/app/prices.csv': 'abf789316b89b54ded950e8f90ab36d673da4cfcbdb32a67c479f8f49a21acac', '/app/daily.csv': 'aeb2060df36d2ec525dccf5ead450db791b893b4137b76d94827c0672e8c79a9'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 9)] for category in categories]
rows = [r for r in rows if r[1] >= 34640000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
