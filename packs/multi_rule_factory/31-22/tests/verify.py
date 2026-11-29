import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'f5c8045630a6675cc7ba5ae0c36b5ac8f12e073647b74ffd0b73487bf5bb414e'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjgsInNlcnZpY2UwIjo5NDIsInNlcnZpY2UxIjo5NDYsInNlcnZpY2UyIjo5MzgsInNlcnZpY2UzIjo5NDQsInNlcnZpY2U0Ijo5NDgsInNlcnZpY2U1Ijo5NDAsInNlcnZpY2U2Ijo5NDYsInNlcnZpY2U3Ijo5NDl9')
