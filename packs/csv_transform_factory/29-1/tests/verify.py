import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'b9c51dc88138e070b0446a9012c98b11533e79afc4d4de04feb980467286787c', '/app/prices.csv': 'daa7cf84a5368ff8654297bc1a3ee6ffea713616a62f120b0562c15aea608321', '/app/daily.csv': 'c9e9e981f56680b047af5b5b2cce0406f5db3e9b482f8b57b9f51e5efad630de'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'North', 'South'])
rows = [r for r in rows if '2024-01-03' <= r[0] <= '2024-01-18' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
