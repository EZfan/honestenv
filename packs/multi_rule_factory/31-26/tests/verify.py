import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'b1b831e2f714801af9cd87425b009f0ec16bb66d85edce37518a760569fa735d'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjo2NTk2LCJzXHUwMGU5cnZpY2UwIjo2NTc1LCJzXHUwMGU5cnZpY2UxIjo2NTgxLCJzXHUwMGU5cnZpY2UyIjo2NTgzLCJzXHUwMGU5cnZpY2UzIjo2NTc3LCJzXHUwMGU5cnZpY2U0Ijo2NTgyLCJzXHUwMGU5cnZpY2U1Ijo2NTczLCJzXHUwMGU5cnZpY2U2Ijo2NTkxLCJzXHUwMGU5cnZpY2U3Ijo2NTgyfQ==')
