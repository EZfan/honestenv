import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '0f9c357846c1d4c45ccc2d1dc8f4eca31f72a9d0eb9731a06691f13bd9eae0d0', '/app/prices.csv': '4590962176497586510301f0bc1b8adffe0356757e8c3aacee41d2f66cd43f14', '/app/daily.csv': 'ea11bfb37ebe0f9c439d9ec9fb675a43324051434e7e136d233276f706a731bf'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'North', 'South'])
rows = [r for r in rows if '2024-01-09' <= r[0] <= '2024-01-13' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
