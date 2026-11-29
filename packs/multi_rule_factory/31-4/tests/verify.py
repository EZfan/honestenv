import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '6fe7fca90cddbbe42da082109c26a248eec1be827c532992564948ac0ff4399a'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQwLDEsNSw5OS45OQpkZXB0MSwxLDYsOTkuOTkKZGVwdDIsMSw3LDk5Ljk5CmRlcHQzLDEsOCw5OS45OQo=')
