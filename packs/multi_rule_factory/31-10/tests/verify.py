import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'c7a806d86ee0024ef67d2fdea25f2ca6bb1fa3388ebc269c733b9aee9f75eb67'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo3MDA3LCJzXHUwMGU5cnZpY2UwIjo3MDIxLCJzXHUwMGU5cnZpY2UxIjo3MDI3LCJzXHUwMGU5cnZpY2UyIjo3MDE2LCJzXHUwMGU5cnZpY2UzIjo3MDIzLCJzXHUwMGU5cnZpY2U0Ijo3MDI3LCJzXHUwMGU5cnZpY2U1Ijo3MDE5LCJzXHUwMGU5cnZpY2U2Ijo3MDM3LCJzXHUwMGU5cnZpY2U3Ijo3MDI3fQ==')
