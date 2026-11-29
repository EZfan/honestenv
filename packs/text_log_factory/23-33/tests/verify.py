import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/access.log': 'ceb7b4c3001a56b9fdc8904b25e46889296b42af065b003ff6ff4ce63307ef22'}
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
    if 5 <= minute < 26 and int(size) >= 3780:
        sums[path.split('/')[1]] += int(size)
rows = sorted(sums, key=lambda s: (-sums[s], s))
expected = 'section\tbytes\n' + ''.join(f'{s}\t{sums[s]}\n' for s in rows)
assert Path(sys.argv[1]).read_bytes() == expected.encode()
