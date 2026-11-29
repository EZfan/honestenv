import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '54f4d5177fd5ec5c28956cb3d40943d857585f4d73d1ef3f92f3b6c89b1c47be', '/app/prices.csv': '3e48f8ca0b14fe8e30b9a594c3b1c512cbecf196e09700a380c5b75654024774', '/app/daily.csv': '7993ac1efc889d0b8268d9fe0dbfee77450e7ec9722e2f5c8bb1ae4bce359fb0'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= 8)] for category in categories]
rows = [r for r in rows if r[1] >= 34070000]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
