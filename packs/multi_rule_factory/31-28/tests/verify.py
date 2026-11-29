import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '4c4e7e2c3d81617626fc591ddbe10413be51270e33ae6e3fba45b64a95b686fd'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQwLDEsNSwxMDAxLjAwCmRlcHQwLDIsMSwxMDAwLjAwCmRlcHQwLDMsMTMsOTkuOTkKZGVwdDEsMSw2LDEwMDEuMDAKZGVwdDEsMiwyLDEwMDAuMDAKZGVwdDEsMywxNCw5OS45OQpkZXB0MiwxLDcsMTAwMS4wMApkZXB0MiwyLDMsMTAwMC4wMApkZXB0MiwzLDE1LDk5Ljk5CmRlcHQzLDEsOCwxMDAxLjAwCmRlcHQzLDIsNCwxMDAwLjAwCmRlcHQzLDMsMTYsOTkuOTkK')
