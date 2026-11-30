import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': 'a582c59c4df8b3cd86de8f390cfb4e546b2e407bf5cecea7287d74176b69728f'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQxLDEsMiw4MDAwMDAwMDAwMDAuMDAKZGVwdDEsMiw2LDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDMsODAwMDAwMDAwMDAwLjAwCmRlcHQyLDIsNyw3MTk3MDE1NjI1MDkuNTcKImTDqXB0LDEzMzk0OTY3OTEiLDEsMSw4MDAwMDAwMDAwMDAuMDAKImTDqXB0LDEzMzk0OTY3OTEiLDIsNSw3MTk3MDE1NjI1MDkuNTcK')
