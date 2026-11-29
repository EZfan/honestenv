import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '90d42a42ed7d71e1558bc6a0265c851d771c598a14b5e02576152c7f20702a87'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQwLDEsNSw5OS45OQpkZXB0MSwxLDYsOTkuOTkKZGVwdDIsMSw3LDk5Ljk5CmRlcHQzLDEsOCw5OS45OQo=')
