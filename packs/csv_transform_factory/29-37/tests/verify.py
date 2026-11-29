import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '01781a9cada38f1d999248df1c339e07b50e352bc72f1713e735ff7daade91c9', '/app/prices.csv': '1995dbc017f654537fca733efbd01c0c080c7d1beb08104d5c64d90309bd3c63', '/app/daily.csv': 'b7ce08325600a86185626797b8608aa45068b9675da28c3fe66edcbb23f84661'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 3)] for category in categories]
rows = [r for r in rows if r[1] >= 45370000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
