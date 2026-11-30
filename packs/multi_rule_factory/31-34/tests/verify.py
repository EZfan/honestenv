import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '0606b4548b6f4ed9d12281df7f913c1affb2aefe63a493ba46cc5bb00350bb56'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo2MzE2LCJzXHUwMGU5cnZpY2UwIjo2MzExLCJzXHUwMGU5cnZpY2UxIjo2MzAxLCJzXHUwMGU5cnZpY2UyIjo2Mjk1LCJzXHUwMGU5cnZpY2UzIjo2MzAxLCJzXHUwMGU5cnZpY2U0Ijo2MjkxLCJzXHUwMGU5cnZpY2U1Ijo2Mjk3LCJzXHUwMGU5cnZpY2U2Ijo2MzAxLCJzXHUwMGU5cnZpY2U3Ijo2MjkzfQ==')
