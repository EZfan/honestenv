import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '71288d4962fe9e235fc5fd1bd4850285fe71180c10a28d91ec0b562041846756', '/app/prices.csv': '68a87f17a14afb36ab95726254600d60944418f3cf63c02ce912bcf4c21f2808', '/app/daily.csv': '968c05809864c444c9839aa12499b20f25f818ae50db0cb108ac3f6ca16daa40'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 3)] for category in categories]
rows = [r for r in rows if r[1] >= 47080000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
