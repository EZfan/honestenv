import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': 'a59957f9a1ad8962943b8d22dd1642a4f95db3779823eeb05078512c2fc47cd1'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQwLDEsMSw4MDAwMDAwMDAwMDAuMDAKZGVwdDAsMiw1LDcxOTcwMTU2MjUwOS41NwpkZXB0MSwxLDIsODAwMDAwMDAwMDAwLjAwCmRlcHQxLDIsNiw3MTk3MDE1NjI1MDkuNTcKZGVwdDIsMSwzLDgwMDAwMDAwMDAwMC4wMApkZXB0MiwyLDcsNzE5NzAxNTYyNTA5LjU3Cg==')
