import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '7b7ef3289033363071294430035ada82db97069daa5bd33b4aa89127a386f6ce', '/app/prices.csv': '1a4a5bd21da1a9271f07b66d18720aff0663fab1936f0e00f87c307b753055b3', '/app/daily.csv': '1220acf44047184a484d198516a2a8ea44a381c61d940a0d0f084425f005f269'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 2)] for category in categories]
rows = [r for r in rows if r[1] >= 24640000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
