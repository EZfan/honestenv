import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '53b8218566c563ae478f73a482bea0cf646daffe2b9ece91a60262fd1e454607', '/app/prices.csv': '87cdf025732cfb5f6d7b6237483f724b1fc0679106d7330eb62e2057f94ad8c5', '/app/daily.csv': 'cd5bf0cdd213117a496e36dc4d3f7566e11ba7739ec131ca8999502fef476eaa'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 6)] for category in categories]
rows = [r for r in rows if r[1] >= 19740000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
