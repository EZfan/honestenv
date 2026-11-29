import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'bf0782b0350ba00816c5f12386798b664a5adb65b394ac75dc1e6a701cf63e4c', '/app/prices.csv': '3b5ef102e2ac794db492e264b00b4bb1e6e78a934435d0c06f084748c72eb4cb', '/app/daily.csv': '1db5ac22bf87e0f7830ab36a71352d09e70f6934e4a82b3cb9076cc5bf418ff3'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'North', 'South'])
rows = [r for r in rows if '2024-01-07' <= r[0] <= '2024-01-13' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
