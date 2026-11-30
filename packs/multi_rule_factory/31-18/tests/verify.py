import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '8d072c6def8b980ab040f0e8029845c2bcb3e2aaacf84afe543032c89a1a19e3'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo2OTk3LCJzXHUwMGU5cnZpY2UwIjo3MDExLCJzXHUwMGU5cnZpY2UxIjo3MDE3LCJzXHUwMGU5cnZpY2UyIjo3MDA3LCJzXHUwMGU5cnZpY2UzIjo3MDEzLCJzXHUwMGU5cnZpY2U0Ijo3MDE4LCJzXHUwMGU5cnZpY2U1Ijo3MDA5LCJzXHUwMGU5cnZpY2U2Ijo3MDI3LCJzXHUwMGU5cnZpY2U3Ijo3MDE4fQ==')
