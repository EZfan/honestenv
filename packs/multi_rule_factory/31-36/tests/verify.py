import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '1c8da4a588859cca4cebf9cc886e61ec84d45ce5feaec84e0cbd4868d4176ec5'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQwLDEsMSw3MTk3MDE1NjI1MDkuNTcKZGVwdDEsMSwyLDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDMsNzE5NzAxNTYyNTA5LjU3Cg==')
