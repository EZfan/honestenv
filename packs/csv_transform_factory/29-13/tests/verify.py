import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '3b7931664c0eafcbd0347100497aa514a4cbc79f07587182bf31c258c6c05efd', '/app/prices.csv': '8c4e745f655ce13b88d42992aefe007296eac947d31695fab4a1093954835ec9', '/app/daily.csv': '8e2de7475f003532bbf9a3e7dd024b8d03fe264ef4947312720d625e7e6ea99a'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['North', 'South'])
rows = [r for r in rows if '2024-01-04' <= r[0] <= '2024-01-18' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
