import csv, random
from pathlib import Path
rng = random.Random(1972985940)
root = Path('/app')
with (root / 'access.log').open('w') as f:
    for i in range(5763):
        host = 'host%02d' % rng.randrange(20)
        minute = rng.randrange(60)
        path = '/%s/item%d' % (rng.choice(['alpha', 'beta', 'gamma', 'delta']), rng.randrange(25))
        status = rng.choice([200, 200, 201, 404, 500, 502, 503])
        f.write(f'{host} - - [01/Jan/2024:12:{minute:02d}:00 +0000] "GET {path} {status} {rng.randrange(1, 10001)}"\n')
