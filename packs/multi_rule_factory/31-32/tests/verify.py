import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '2ef773ca87bcfd4670f55f061eebeee8a5ce1f64ce060eb3bbd299a10b6ada77'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQxLDEsMiw4MDAwMDAwMDAwMDAuMDAKZGVwdDEsMiw2LDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDMsODAwMDAwMDAwMDAwLjAwCmRlcHQyLDIsNyw3MTk3MDE1NjI1MDkuNTcKImTDqXB0LDExNTE5NTk0NTYiLDEsMSw4MDAwMDAwMDAwMDAuMDAKImTDqXB0LDExNTE5NTk0NTYiLDIsNSw3MTk3MDE1NjI1MDkuNTcK')
