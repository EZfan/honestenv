import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'c20792fe1124cd303a892bbd0f8da3f1ff99f2e33d11f1e50b402b8741aa4e86'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjYsInNlcnZpY2UwIjo5MzgsInNlcnZpY2UxIjo5NDQsInNlcnZpY2UyIjo5NDgsInNlcnZpY2UzIjo5NDAsInNlcnZpY2U0Ijo5NTgsInNlcnZpY2U1Ijo5NDgsInNlcnZpY2U2Ijo5NDIsInNlcnZpY2U3Ijo5NDh9')
