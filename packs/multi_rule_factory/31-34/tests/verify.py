import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '47f928233c19a7275bf8705200bba158e0e32f546fb6b56d071deda48aed9378'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5NjMsInNlcnZpY2UwIjo5NTgsInNlcnZpY2UxIjo5NDgsInNlcnZpY2UyIjo5NDIsInNlcnZpY2UzIjo5NDgsInNlcnZpY2U0Ijo5MzgsInNlcnZpY2U1Ijo5NDQsInNlcnZpY2U2Ijo5NDgsInNlcnZpY2U3Ijo5NDB9')
