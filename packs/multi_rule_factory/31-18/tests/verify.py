import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '70952ed7ed9e7c7d54ead3734b5401dc5f87784582458cc91286d25828fb6a25'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjgsInNlcnZpY2UwIjo5NDIsInNlcnZpY2UxIjo5NDgsInNlcnZpY2UyIjo5MzgsInNlcnZpY2UzIjo5NDQsInNlcnZpY2U0Ijo5NDksInNlcnZpY2U1Ijo5NDAsInNlcnZpY2U2Ijo5NTgsInNlcnZpY2U3Ijo5NDl9')
