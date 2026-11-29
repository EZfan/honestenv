import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '1602eee5ba9559da948b5500d38ce841f89463f7a9b67c2ba65b24b398d918aa', '/app/prices.csv': '088fc9bf22b5a2688f853724a6fbaa56746e2b87e9c789034c109109927dc745', '/app/daily.csv': 'e74de72294faa5c2907d1f189bf46a0fca53187ce9ecd0be35fea1e39ac3de6c'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 5)] for category in categories]
rows = [r for r in rows if r[1] >= 14703319]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
