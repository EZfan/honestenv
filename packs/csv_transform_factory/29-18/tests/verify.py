import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '5d75b79b3db7ab58deaa946198f834186a8b64c04e5d30ff751d4b6578ec0e97', '/app/prices.csv': 'f2c20cc737bf2828e7cb79d9001d8d4dbbbbfd202f266d2faab32d3ce26a1efc', '/app/daily.csv': '9104e8d614f510623e9858a9005e165f08828e478613418d020616cb9ea8b15c'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 5)] for category in categories]
rows = [r for r in rows if r[1] >= 37790000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
