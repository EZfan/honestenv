import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'd15cb9251b5bc3ceed8db78ea204ee35ad5fd04773608626eac668814e0e6a99', '/app/prices.csv': 'ba09d1de15a9db282b0af013df13b55ee19b10c1d7d145b4c318d273bd02b733', '/app/daily.csv': '26a36e0b20378eb29049ca96a14865b4b6a52a391585fa81c51617f295f282ec'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'South'])
rows = [r for r in rows if '2024-01-08' <= r[0] <= '2024-01-14' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
