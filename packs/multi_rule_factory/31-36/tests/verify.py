import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '2cc75f10f99ac5346e0a6de64e47f24c29ad685e87e719fda98c0b63278000be'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQxLDEsMiw4MDAwMDAwMDAwMDAuMDAKZGVwdDEsMiw2LDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDMsODAwMDAwMDAwMDAwLjAwCmRlcHQyLDIsNyw3MTk3MDE1NjI1MDkuNTcKImTDqXB0LDE0MTM1NzYxMzciLDEsMSw4MDAwMDAwMDAwMDAuMDAKImTDqXB0LDE0MTM1NzYxMzciLDIsNSw3MTk3MDE1NjI1MDkuNTcK')
