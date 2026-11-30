import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '17859c704d7b9258e24a739c0f2813c6b4eef52586515bfbb8ed2699840a118b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjYsInNlcnZpY2UwIjo5NDMsInNlcnZpY2UxIjo5NDgsInNlcnZpY2UyIjo5MzksInNlcnZpY2UzIjo5NDUsInNlcnZpY2U0Ijo5NDksInNlcnZpY2U1Ijo5NDAsInNlcnZpY2U2Ijo5NTgsInNlcnZpY2U3Ijo5NDh9')
