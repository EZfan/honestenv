import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': 'fe938b29a98ee6fa0729135f445b70ae2bea6fd8f0974a23a8a7f7ce9de20511'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjozNDM1LCJzXHUwMGU5cnZpY2UwIjozNDU3LCJzXHUwMGU5cnZpY2UxIjozNDQ5LCJzXHUwMGU5cnZpY2UyIjozNDY3LCJzXHUwMGU5cnZpY2UzIjozNDU3LCJzXHUwMGU5cnZpY2U0IjozNDUxLCJzXHUwMGU5cnZpY2U1IjozNDU3LCJzXHUwMGU5cnZpY2U2IjozNDQ3LCJzXHUwMGU5cnZpY2U3IjozNDUzfQ==')
