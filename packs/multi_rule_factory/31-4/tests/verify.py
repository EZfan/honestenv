import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '61fac2e9f6c3a9b5922ee3bc61e7ccdd1a5fb49848d6d293167eb13d5c77839c'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQxLDEsMiw4MDAwMDAwMDAwMDAuMDAKZGVwdDEsMiw2LDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDMsODAwMDAwMDAwMDAwLjAwCmRlcHQyLDIsNyw3MTk3MDE1NjI1MDkuNTcKImTDqXB0LDI1MzcyMTMyNiIsMSwxLDgwMDAwMDAwMDAwMC4wMAoiZMOpcHQsMjUzNzIxMzI2IiwyLDUsNzE5NzAxNTYyNTA5LjU3Cg==')
