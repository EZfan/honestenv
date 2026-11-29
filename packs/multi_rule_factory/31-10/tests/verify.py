import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'a72e24c809bbc2b5e78755c8d6d502e0cb62b117f9083e19f8fbb4d508974b2d'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjgsInNlcnZpY2UwIjo5NDIsInNlcnZpY2UxIjo5NDgsInNlcnZpY2UyIjo5MzcsInNlcnZpY2UzIjo5NDQsInNlcnZpY2U0Ijo5NDgsInNlcnZpY2U1Ijo5NDAsInNlcnZpY2U2Ijo5NTgsInNlcnZpY2U3Ijo5NDh9')
