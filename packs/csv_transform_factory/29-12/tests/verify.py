import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'f52b881db10fce46f3e55676cd407681313244c742f8cd920c518bd591d15603', '/app/prices.csv': '0cabdd0f7f66810389f199dfe851a50bca4deb2198215616e31c560e83cdb096', '/app/daily.csv': 'e1d8ece8bf6a56a9aee44d382dafb3e8314e7308a5e07fe1adac21d175a5a4d8'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 3)] for category in categories]
rows = [r for r in rows if r[1] >= 24040000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
