import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '283c044d8adab60a6938a31801b8eafea584a12b14d7807dc23b6207d8b5fa1d', '/app/prices.csv': '33d5c838563b483db8c6d9938a43873a20c315e03c5ff0beed8d5a100eee701e', '/app/daily.csv': '0e9fd901f2ca9f17f44e3ccd7d9db6629a5f27fcc13b7679911cacdfa538a81e'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 3)] for category in categories]
rows = [r for r in rows if r[1] >= 23790000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
