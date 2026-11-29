import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '8f67f13088d576cc4ffcf7a6262990f25c16864e89a197fd9c9110e009906fa9'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5NjMsInNlcnZpY2UwIjo5NTgsInNlcnZpY2UxIjo5NDgsInNlcnZpY2UyIjo5NDIsInNlcnZpY2UzIjo5NDgsInNlcnZpY2U0Ijo5MzgsInNlcnZpY2U1Ijo5NDQsInNlcnZpY2U2Ijo5NDgsInNlcnZpY2U3Ijo5NDB9')
