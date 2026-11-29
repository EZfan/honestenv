import sys
import hashlib
from pathlib import Path
FIXTURES = {'/app/access.log': '40bc058ea39eb228a46aae21c58b4a247871e1292c9bdc88c1698baa5b183d6e'}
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
rows = sorted(counts, key=lambda h: (-counts[h], h))[:15]
expected = 'host\trequests\terrors\n' + ''.join(f'{h}\t{counts[h]}\t{errors[h]}\n' for h in rows)
assert Path(sys.argv[1]).read_bytes() == expected.encode()
