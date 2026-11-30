import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'bc4ca789d8b2b034b1c1fc829eb3f64658fe070ac52994b7f9e5a5e3b7c5f44b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjoxMzg3LCJzXHUwMGU5cnZpY2UwIjoxNDAxLCJzXHUwMGU5cnZpY2UxIjoxNDA1LCJzXHUwMGU5cnZpY2UyIjoxMzk3LCJzXHUwMGU5cnZpY2UzIjoxNDAzLCJzXHUwMGU5cnZpY2U0IjoxNDA3LCJzXHUwMGU5cnZpY2U1IjoxMzk5LCJzXHUwMGU5cnZpY2U2IjoxNDA1LCJzXHUwMGU5cnZpY2U3IjoxNDA4fQ==')
