import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '8fe698c8b74bf7690559ca251fd0286b718d5368013b1b5490fd154b6b579fef'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjgsInNlcnZpY2UwIjo5NDIsInNlcnZpY2UxIjo5NDgsInNlcnZpY2UyIjo5MzcsInNlcnZpY2UzIjo5NDQsInNlcnZpY2U0Ijo5NDgsInNlcnZpY2U1Ijo5NDAsInNlcnZpY2U2Ijo5NTgsInNlcnZpY2U3Ijo5NDh9')
