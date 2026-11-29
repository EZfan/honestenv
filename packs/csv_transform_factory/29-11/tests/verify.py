import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '8c48d8229804566ceada111adf528af0c36188c4475e1b2d13959beca9bf1d5a', '/app/prices.csv': '5c4a2f774475464ff65cfb93d8ec4cd0fc14a83bc481eb85777fe8bf15ff4054', '/app/daily.csv': 'c55bdb82ce5dfb7281f76fa449813e8c8fb5b1ea0f79fb89fd39ae6da62cdcae'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 5)] for category in categories]
rows = [r for r in rows if r[1] >= 13285080]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
