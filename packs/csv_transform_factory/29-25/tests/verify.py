import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'e0c14f0617c7fab58315b7659b68465109d5ce099fdc07cbd2f245f6156ab993', '/app/prices.csv': 'ce12db4a118d5dbd52283e9e9e231a075ee2d4d469fee516bf473744022984a4', '/app/daily.csv': 'e6fff0e1b21c332fb1e3f49284a246c42868877565ef5c00eede0637a1504fc3'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'North', 'South'])
rows = [r for r in rows if '2024-01-09' <= r[0] <= '2024-01-16' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
