import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/access.log': '4053a4b37a422e362f4ffc1cc5a1a9203af8d246dcc089de49a39a89def9870f'}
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
rows = sorted(counts, key=lambda h: (-counts[h], h))[:5]
expected = 'host\trequests\terrors\n' + ''.join(f'{h}\t{counts[h]}\t{errors[h]}\n' for h in rows)
assert Path(sys.argv[1]).read_bytes() == expected.encode()
