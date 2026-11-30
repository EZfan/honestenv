import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '0bf9278d333e070b1b61f6c073143fbc65368f199b4400c7fc9053d0e703c449'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQxLDEsMiw4MDAwMDAwMDAwMDAuMDAKZGVwdDEsMiw2LDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDMsODAwMDAwMDAwMDAwLjAwCmRlcHQyLDIsNyw3MTk3MDE1NjI1MDkuNTcKImTDqXB0LDExNDA4MTQ5NjciLDEsMSw4MDAwMDAwMDAwMDAuMDAKImTDqXB0LDExNDA4MTQ5NjciLDIsNSw3MTk3MDE1NjI1MDkuNTcK')
