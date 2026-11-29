import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/access.log': '2193ead374133e36d41bb2529bd315af6d00aadea83c28a43bb4f1da73bdf24b'}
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
    if 27 <= minute < 39 and int(size) >= 4786:
        sums[path.split('/')[1]] += int(size)
rows = sorted(sums, key=lambda s: (-sums[s], s))
expected = 'section\tbytes\n' + ''.join(f'{s}\t{sums[s]}\n' for s in rows)
assert Path(sys.argv[1]).read_bytes() == expected.encode()
