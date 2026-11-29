import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/access.log': '5590f407cd3da6d5f698dce2127ca5f21df30d8ade4580f4149e66aa31f6169a'}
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
    if 13 <= minute < 36 and int(size) >= 2371:
        sums[path.split('/')[1]] += int(size)
rows = sorted(sums, key=lambda s: (-sums[s], s))
expected = 'section\tbytes\n' + ''.join(f'{s}\t{sums[s]}\n' for s in rows)
assert Path(sys.argv[1]).read_bytes() == expected.encode()
