import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'd4eb65f6779db46adc13987da710bf0f49910dd244b0d5f014e4b88ec22a5905', '/app/prices.csv': '04455b3b81ef6132882abf47d2daeebb9bacb42fcabb772047c0fa366f8a6244', '/app/daily.csv': '01c39e503f475e07fc67d279dea7f2404b1ce1e33cb757fa08a6c829d9d5346c'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 9)] for category in categories]
rows = [r for r in rows if r[1] >= 17520000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
