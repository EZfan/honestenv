import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'b85890daedaeb9090aa0c9c5c89d7f7356cd3749303367bde46aa09106172436'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5NjMsInNlcnZpY2UwIjo5NDIsInNlcnZpY2UxIjo5NDgsInNlcnZpY2UyIjo5NTAsInNlcnZpY2UzIjo5NDQsInNlcnZpY2U0Ijo5NDksInNlcnZpY2U1Ijo5NDAsInNlcnZpY2U2Ijo5NTgsInNlcnZpY2U3Ijo5NDl9')
