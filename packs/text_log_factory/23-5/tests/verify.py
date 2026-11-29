import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/access.log': 'fbf5f4f36c08f08b46a035c4abb848ae441ab589b85ae21cd5958d89261f1e31'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest
import re
from collections import Counter
from pathlib import Path
counts, errors = Counter(), Counter()
for line in Path('/app/access.log').read_text().splitlines():
    m = re.fullmatch(r'(\S+) - - \[([^]]+)\] "(\S+) (\S+) (\d+) (\d+)"', line)
    assert m
    host, _, _, _, status, _ = m.groups()
    counts[host] += 1
    errors[host] += 500 <= int(status) < 600
rows = sorted(counts, key=lambda h: (-counts[h], h))[:7]
expected = 'host\trequests\terrors\n' + ''.join(f'{h}\t{counts[h]}\t{errors[h]}\n' for h in rows)
assert Path(sys.argv[1]).read_bytes() == expected.encode()
