import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '5b86aa858b68a64f3417cb7cc6fbcd1a760f4c7c16434fb9430f85bfcc534fe9', '/app/prices.csv': 'cc7dcf4437a72183116bacf2a64af0bc9759c8a60751436f5605d534035adcd8', '/app/daily.csv': '11f535e43dfaa96706125330a849a49dcdba23ef25200f3a2972571f4200151d'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'North', 'South'])
rows = [r for r in rows if '2024-01-08' <= r[0] <= '2024-01-21' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
