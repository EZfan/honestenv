import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '57d5bd96130f8a4f080e172830763c2afd04a0cbd3a5a88a3f4a8230a260d07d', '/app/prices.csv': '4338c19c722a0274f1bc8e3a65bc1f34b77994191cd558f22975777fb174d58b', '/app/daily.csv': '39059fcec407447d5272d7d259016412fa0c0c564de2c5a2c410e607765261bf'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'North', 'South'])
rows = [r for r in rows if '2024-01-04' <= r[0] <= '2024-01-14' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
