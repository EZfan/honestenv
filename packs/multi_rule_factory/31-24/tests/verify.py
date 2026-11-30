import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': 'd94fbce71eeed3d8d8c99e42078a35f4643090e648f046237dde8c951120f797'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQxLDEsNiw4MDAwMDAwMDAwMDEuMDAKZGVwdDEsMiwyLDgwMDAwMDAwMDAwMC4wMApkZXB0MSwzLDEwLDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDcsODAwMDAwMDAwMDAxLjAwCmRlcHQyLDIsMyw4MDAwMDAwMDAwMDAuMDAKZGVwdDIsMywxMSw3MTk3MDE1NjI1MDkuNTcKImTDqXB0LDk3Njc4NTg4MCIsMSw1LDgwMDAwMDAwMDAwMS4wMAoiZMOpcHQsOTc2Nzg1ODgwIiwyLDEsODAwMDAwMDAwMDAwLjAwCiJkw6lwdCw5NzY3ODU4ODAiLDMsOSw3MTk3MDE1NjI1MDkuNTcK')
