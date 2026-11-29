import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '39709e13d2678ced7b06a3e4923c3f3b987d9c6a143757a5368bf69fd16ccb6e', '/app/prices.csv': 'ae977a65d169d1d6a68ad1368a22b2ee206bc0e974b41e3090ed277598822f94', '/app/daily.csv': 'deb274f808a998d6276d2899c4ac8e88fe3a0224d85b91336644b8af5f640e85'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'South'])
rows = [r for r in rows if '2024-01-04' <= r[0] <= '2024-01-12' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
