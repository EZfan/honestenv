import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'c10884ed9cb640eb41fb084d465e60a9eaba48d1481b878ea1e1601496d8deea'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjoxMzE1LCJzXHUwMGU5cnZpY2UwIjoxMzQ1LCJzXHUwMGU5cnZpY2UxIjoxMzM1LCJzXHUwMGU5cnZpY2UyIjoxMzI5LCJzXHUwMGU5cnZpY2UzIjoxMzM1LCJzXHUwMGU5cnZpY2U0IjoxMzI0LCJzXHUwMGU5cnZpY2U1IjoxMzMxLCJzXHUwMGU5cnZpY2U2IjoxMzM1LCJzXHUwMGU5cnZpY2U3IjoxMzI3fQ==')
