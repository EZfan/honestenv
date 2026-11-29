import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '8ee853ef9c7f0769a441a8c0040716b4524fcc574e4fd55f01e89046af304a33', '/app/prices.csv': '2c186a8d75389d0a1c90afd96d8744aa3a3d1d6ee0e478bf1d85a5e8c6956043', '/app/daily.csv': 'b7a0fa6809bdfb72744dd5b748bc2294532dbbd007f2abccc254b3b965a37eac'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'South'])
rows = [r for r in rows if '2024-01-02' <= r[0] <= '2024-01-14' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
