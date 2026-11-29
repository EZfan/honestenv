import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '696920e2a3050793ee39d23201b71d4601b80b6241f1dda3f1930637eabae95b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjYsInNlcnZpY2UwIjo5NDgsInNlcnZpY2UxIjo5NDAsInNlcnZpY2UyIjo5NTgsInNlcnZpY2UzIjo5NDgsInNlcnZpY2U0Ijo5NDIsInNlcnZpY2U1Ijo5NDYsInNlcnZpY2U2Ijo5MzksInNlcnZpY2U3Ijo5NDR9')
