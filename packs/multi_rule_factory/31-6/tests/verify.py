import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '1c23f5407d6c25424dc85b7894017e5925ac068e6ad668e90f2e944497848e99'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo2MTM4LCJzXHUwMGU5cnZpY2UwIjo2MTYwLCJzXHUwMGU5cnZpY2UxIjo2MTUyLCJzXHUwMGU5cnZpY2UyIjo2MTcwLCJzXHUwMGU5cnZpY2UzIjo2MTYwLCJzXHUwMGU5cnZpY2U0Ijo2MTU0LCJzXHUwMGU5cnZpY2U1Ijo2MTU4LCJzXHUwMGU5cnZpY2U2Ijo2MTUxLCJzXHUwMGU5cnZpY2U3Ijo2MTU2fQ==')
