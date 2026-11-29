import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'ac38696cc1bf8b8c10b7e9530bc0519ef32f23f259eb79d82ad71ecf18574ad3'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjgsInNlcnZpY2UwIjo5NTgsInNlcnZpY2UxIjo5NDgsInNlcnZpY2UyIjo5NDIsInNlcnZpY2UzIjo5NDgsInNlcnZpY2U0Ijo5MzcsInNlcnZpY2U1Ijo5NDQsInNlcnZpY2U2Ijo5NDgsInNlcnZpY2U3Ijo5NDB9')
