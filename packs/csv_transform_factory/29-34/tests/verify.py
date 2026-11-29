import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '5bef0794383b713938ce13bab0fa18a3cbf7631b6302a0a75b82924dce44b911', '/app/prices.csv': '5c96d2537be0fa5e886bfd1be8261a9b6971411d7789dae6886ae5d214404bba', '/app/daily.csv': '2462cc5586ffe55a4c937a75caa229872878135415f91432b3bae3427a1e970b'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['North', 'South'])
rows = [r for r in rows if '2024-01-07' <= r[0] <= '2024-01-16' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
