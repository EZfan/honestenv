import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'd9adc5b8f0f2d9342c61d9b7b5d971234d635698dde8e08c8293129a1e71659e'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjYsInNlcnZpY2UwIjo5NDMsInNlcnZpY2UxIjo5NDgsInNlcnZpY2UyIjo5MzksInNlcnZpY2UzIjo5NDUsInNlcnZpY2U0Ijo5NDksInNlcnZpY2U1Ijo5NDAsInNlcnZpY2U2Ijo5NTgsInNlcnZpY2U3Ijo5NDh9')
