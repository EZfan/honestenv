import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '0183c2a98be415959a973a806238efd8860e81519157926909f347e7907b810c'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo5MjYsInNlcnZpY2UwIjo5MzgsInNlcnZpY2UxIjo5NDQsInNlcnZpY2UyIjo5NDgsInNlcnZpY2UzIjo5NDAsInNlcnZpY2U0Ijo5NTgsInNlcnZpY2U1Ijo5NDgsInNlcnZpY2U2Ijo5NDIsInNlcnZpY2U3Ijo5NDh9')
