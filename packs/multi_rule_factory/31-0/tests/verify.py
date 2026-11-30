import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '7efaf45df6deaad314bba1466cf5bfcfb0f8ae7a6357cfe5ec30f7fd6912c182'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQxLDEsMiw4MDAwMDAwMDAwMDAuMDAKZGVwdDEsMiw2LDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDMsODAwMDAwMDAwMDAwLjAwCmRlcHQyLDIsNyw3MTk3MDE1NjI1MDkuNTcKImTDqXB0LDI2MzY3MzMwIiwxLDEsODAwMDAwMDAwMDAwLjAwCiJkw6lwdCwyNjM2NzMzMCIsMiw1LDcxOTcwMTU2MjUwOS41Nwo=')
