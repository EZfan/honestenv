import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '58b427a9cba7c6dcba0e8e5b2ef67ea0492622fa29f99c7fbb15f9dfcf4cf730'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo2ODY3LCJzXHUwMGU5cnZpY2UwIjo2ODg0LCJzXHUwMGU5cnZpY2UxIjo2ODg5LCJzXHUwMGU5cnZpY2UyIjo2ODgwLCJzXHUwMGU5cnZpY2UzIjo2ODg2LCJzXHUwMGU5cnZpY2U0Ijo2ODkwLCJzXHUwMGU5cnZpY2U1Ijo2ODgxLCJzXHUwMGU5cnZpY2U2Ijo2ODk5LCJzXHUwMGU5cnZpY2U3Ijo2ODg5fQ==')
