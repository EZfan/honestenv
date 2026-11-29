import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'e048e83d9777737a9f363d2e33f2461a98413b5142b1970d863fe7ca276fa4d6', '/app/prices.csv': 'f1c66b05e80ca82eef3fdfc7365a1a1ac23ac0d11afc38ec01d594b28b02fe1a', '/app/daily.csv': 'a3133f4759ddde0699182cc72052fd6d4e9b723d280b5a5db9b0d6742e810bb3'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'North', 'South'])
rows = [r for r in rows if '2024-01-08' <= r[0] <= '2024-01-20' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
