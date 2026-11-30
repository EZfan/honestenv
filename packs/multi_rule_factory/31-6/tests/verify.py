import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '5f45b5ff8fd2bb91a3d5f63d83277df546d8b0a33b5c15944fcf4ab68fdca831'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjYsInNlcnZpY2UwIjo5NDgsInNlcnZpY2UxIjo5NDAsInNlcnZpY2UyIjo5NTgsInNlcnZpY2UzIjo5NDgsInNlcnZpY2U0Ijo5NDIsInNlcnZpY2U1Ijo5NDYsInNlcnZpY2U2Ijo5MzksInNlcnZpY2U3Ijo5NDR9')
