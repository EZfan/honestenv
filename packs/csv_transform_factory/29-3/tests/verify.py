import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/records.csv': '94c0edded5820a22b5750f3a2b884790e130323c25581bf7914421c733dfa916', '/app/prices.csv': 'f79ebbb2e44e3485e82a58b71639b893d18074030fd6abaec45651ce124821a8', '/app/daily.csv': 'b45e9e1043748859972fadfbe45b0c76649888c28cdde5a090e06dfb77abdfcf'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted(['East, Central', 'North', 'South'])
rows = [r for r in rows if '2024-01-10' <= r[0] <= '2024-01-16' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path(sys.argv[1]).read_bytes() == buf.getvalue().encode()
