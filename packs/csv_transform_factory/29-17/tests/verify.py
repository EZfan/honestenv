import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'b0b086ed74d32fe3502df50636cbbcbdb4a9f78dbb195ffbdbc2d46d586892f2', '/app/prices.csv': '01a6e1309e4a4c11f612a141ba52b8ceb0bdf7756716b8d519d7c3343706bb23', '/app/daily.csv': '5c2eb7222fe9581c9dfd95567f3f62136b4eafa919380f7e0c82061b482b4edb'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 1)] for category in categories]
rows = [r for r in rows if r[1] >= 22608867]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
