import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'd3ee11878c874028627c2e690833d3cb33a3b03bbb50424da1e4a0c2322dc27b', '/app/prices.csv': '97872c51dc596dc7285474f8e47a54141e77afc93192e3d4bc7277ccf10f4166', '/app/daily.csv': 'a816a0b5513929879fae49d708f1b594adc44d6a7273c3e926111871334f0fcf'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 3)] for category in categories]
rows = [r for r in rows if r[1] >= 19062135]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
