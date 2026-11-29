import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '68d4db83d7492a0dd1f8fb04c2b5803d08da35309fcb67518d7c0a11021e8999'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQwLDEsNSwxMDAxLjAwCmRlcHQwLDIsMSwxMDAwLjAwCmRlcHQwLDMsMTMsOTkuOTkKZGVwdDEsMSw2LDEwMDEuMDAKZGVwdDEsMiwyLDEwMDAuMDAKZGVwdDEsMywxNCw5OS45OQpkZXB0MiwxLDcsMTAwMS4wMApkZXB0MiwyLDMsMTAwMC4wMApkZXB0MiwzLDE1LDk5Ljk5CmRlcHQzLDEsOCwxMDAxLjAwCmRlcHQzLDIsNCwxMDAwLjAwCmRlcHQzLDMsMTYsOTkuOTkK')
