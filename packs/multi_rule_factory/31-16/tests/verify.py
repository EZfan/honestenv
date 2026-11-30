import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '97e307db4bab8fe35e215268c37e0ffed865990e7480969955586ccbaf8edaa0'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQxLDEsMiw4MDAwMDAwMDAwMDAuMDAKZGVwdDEsMiw2LDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDMsODAwMDAwMDAwMDAwLjAwCmRlcHQyLDIsNyw3MTk3MDE1NjI1MDkuNTcKImTDqXB0LDI1MzQ4MzE4MCIsMSwxLDgwMDAwMDAwMDAwMC4wMAoiZMOpcHQsMjUzNDgzMTgwIiwyLDUsNzE5NzAxNTYyNTA5LjU3Cg==')
