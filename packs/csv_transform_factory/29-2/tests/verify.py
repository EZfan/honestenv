import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'd09770e183c10b3d0013c7fb5da888fc219551ff1bd12145a1d8c6b3a218dcb2', '/app/prices.csv': 'fa813995529c661ac22eb9b611f09c4f4ffb203e1385fecd4e536610f014b037', '/app/daily.csv': '2b590a146035c135a3e8f618800510e9e87fed9bd401aad135634db782cf6c5f'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 10)] for category in categories]
rows = [r for r in rows if r[1] >= 29630000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
