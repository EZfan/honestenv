import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '48b8a8eedd1a9f60241babf311e49cd293ffb80cfaadb35a81b588116f68de4e', '/app/prices.csv': '42c72ec5d2a4ee3fab926dd6c32f9d267ca76de6a9827193dd17f89147a3291a', '/app/daily.csv': '94daf32ef2d6c4ed50abed1fb025fdabac4477089c71a6f335139786d2c27380'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 1)] for category in categories]
rows = [r for r in rows if r[1] >= 20595881]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
