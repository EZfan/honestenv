import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '573546ad858566320e249d22b2c0c21013a74457e5e3ee6c81c24e8438d9af7c', '/app/prices.csv': 'd40d21712a79bac416189330fbe86937e730c72e495981db8d6271fbbb52999b', '/app/daily.csv': '361df1d1ad2bed98508756b6306460e02146e29e8f691eca679c327ad9910262'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 6)] for category in categories]
rows = [r for r in rows if r[1] >= 16163002]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
