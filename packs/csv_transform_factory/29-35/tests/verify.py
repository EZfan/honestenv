import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '2011cbbad2c0e9b68de220e5e9a7fedd843ca74b6bb0eea0d2d17e09db4bf142', '/app/prices.csv': 'd1ba7a93193dde440bc683a0c6fded2fdcf4a41f4dfb9d0bf296e67852193eff', '/app/daily.csv': 'f67a6c7b209bd3967c76bf1c3c22ba6d362f0f85d02ee82862dce8e0b1014638'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'South'])
rows = [r for r in rows if '2024-01-09' <= r[0] <= '2024-01-21' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
