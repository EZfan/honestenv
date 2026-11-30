import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'd1786179d562a121bb0f39c651789bdcfad6461e02df4cf081f0a350c57c01bc'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjgsInNlcnZpY2UwIjo5NTgsInNlcnZpY2UxIjo5NDgsInNlcnZpY2UyIjo5NDIsInNlcnZpY2UzIjo5NDgsInNlcnZpY2U0Ijo5MzcsInNlcnZpY2U1Ijo5NDQsInNlcnZpY2U2Ijo5NDgsInNlcnZpY2U3Ijo5NDB9')
