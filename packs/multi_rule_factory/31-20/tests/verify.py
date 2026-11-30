import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': 'c4f7967a155cbf805f75ec4ab44f87e98464a07dae468830be17f8ba247bd9ed'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQxLDEsMiw4MDAwMDAwMDAwMDAuMDAKZGVwdDEsMiw2LDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDMsODAwMDAwMDAwMDAwLjAwCmRlcHQyLDIsNyw3MTk3MDE1NjI1MDkuNTcKImTDqXB0LDEwNjg3MTU0NTAiLDEsMSw4MDAwMDAwMDAwMDAuMDAKImTDqXB0LDEwNjg3MTU0NTAiLDIsNSw3MTk3MDE1NjI1MDkuNTcK')
