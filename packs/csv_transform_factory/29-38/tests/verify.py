import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '6b59489e40fdd2bc5399ac5ff132977666a7ec9eaac21420c49d729d60b39e41', '/app/prices.csv': '59b71bf355fd878f7582a247f27fec34ea02db6d32fd76dc244f3b35ba74db5c', '/app/daily.csv': '4a979223ae0c14d309ea7556a5e484d20aebb102ce1f6957c8553783c6acdaa6'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'North', 'South'])
rows = [r for r in rows if '2024-01-10' <= r[0] <= '2024-01-18' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
