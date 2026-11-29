import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '157a0b0bee5fdd5aefb8e928440c512e447e73b89cc37185e8a9bdc092a8e3a4'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjYsInNlcnZpY2UwIjo5NDgsInNlcnZpY2UxIjo5NDAsInNlcnZpY2UyIjo5NTgsInNlcnZpY2UzIjo5NDgsInNlcnZpY2U0Ijo5NDIsInNlcnZpY2U1Ijo5NDgsInNlcnZpY2U2Ijo5MzgsInNlcnZpY2U3Ijo5NDR9')
