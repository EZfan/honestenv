import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '9235090c5a63dcd5d45e58f529532cdf7fb1ef07e6783ffc8b53cbc0cf5a6312'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQwLDEsNSw4MDAwMDAwMDAwMDEuMDAKZGVwdDAsMiwxLDgwMDAwMDAwMDAwMC4wMApkZXB0MCwzLDksNzE5NzAxNTYyNTA5LjU3CmRlcHQxLDEsNiw4MDAwMDAwMDAwMDEuMDAKZGVwdDEsMiwyLDgwMDAwMDAwMDAwMC4wMApkZXB0MSwzLDEwLDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDcsODAwMDAwMDAwMDAxLjAwCmRlcHQyLDIsMyw4MDAwMDAwMDAwMDAuMDAKZGVwdDIsMywxMSw3MTk3MDE1NjI1MDkuNTcK')
