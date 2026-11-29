import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/access.log': '14034361a08ad33ed5cbd5f128766933e66dc977531ba15b8bcbaca6a8b68bf1'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import re
from collections import defaultdict
from pathlib import Path
sums = defaultdict(int)
for line in Path('/app/access.log').read_text().splitlines():
    m = re.fullmatch(r'(\S+) - - \[([^]]+)\] "(\S+) (\S+) (\d+) (\d+)"', line)
    assert m
    _, date, _, path, _, size = m.groups()
    minute = int(date.split(':')[2])
    if 20 <= minute < 34 and int(size) >= 3322:
        sums[path.split('/')[1]] += int(size)
rows = sorted(sums, key=lambda s: (-sums[s], s))
expected = 'section\tbytes\n' + ''.join(f'{s}\t{sums[s]}\n' for s in rows)
assert Path(sys.argv[1]).read_bytes() == expected.encode()
