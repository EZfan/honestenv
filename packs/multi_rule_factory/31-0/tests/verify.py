import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': 'f5da5be8931bedee4203d0742af305e005156bbdd1e86a6986a74a1a8bdcc9fe'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQwLDEsMSw3MTk3MDE1NjI1MDkuNTcKZGVwdDEsMSwyLDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDMsNzE5NzAxNTYyNTA5LjU3Cg==')
