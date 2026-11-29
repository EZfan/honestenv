import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '357ba02a7969b0774573d0f341ca84804f28c637d74e09240a469d1359d6d6c2', '/app/prices.csv': '17420e367562f614010db598878eb45d60509b6dbe4827ac0ddc2278fa942b9c', '/app/daily.csv': '6fccdd2a19714fe677242d8f8f29c85d9ebed18704ef3a8f85b5e577efb25a9c'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 7)] for category in categories]
rows = [r for r in rows if r[1] >= 49090000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
