import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'a6aac78e979379035dd73c5cd07005b1702d2060aff1de058543aef7f07cefc1', '/app/prices.csv': 'ae19765936eeefe8e78082d2548e9071aa691b1df9b310dda2ed1e2416a1e4d1', '/app/daily.csv': '7fbc149d16ad078b6b51d609a98d42b2011f2fa8fdd825b454eec2b6d7c18b90'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 5)] for category in categories]
rows = [r for r in rows if r[1] >= 34940000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
