import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '4c4ecb98fdae5cd7fbef176436f764926aefe122a8a22c419829a9e1456055dd', '/app/prices.csv': '5b2b7a533959f6cdb4b676da6d286a08a2811d8a74ece29ce4ec2113e0a3991e', '/app/daily.csv': '26d03e8f321620bcd8c959a72b8d2511857d8c09f24193506922a296570bf8b2'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 8)] for category in categories]
rows = [r for r in rows if r[1] >= 12018740]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
