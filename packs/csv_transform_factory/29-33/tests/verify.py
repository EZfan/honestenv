import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': 'afa5f42a1fc9867eb9a7962b7c35a36b2f50808c76c4d0a40a70e0c5b29a8169', '/app/prices.csv': '8d728e188f6f72d2055dbd949fd5d8e1a0adfb45abbf89111e81011423c63d3a', '/app/daily.csv': 'ff1970a80462eaf19dee89db1cd1339cff978640d213f4c4e525767a4e6d284d'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['North', 'South'])
rows = [r for r in rows if '2024-01-02' <= r[0] <= '2024-01-07' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
