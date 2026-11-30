import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '0335d0c4f3cfb67caf3ab0504e1541c5866ffd75aeccb0b6d2f695a520926317'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQwLDEsNSw4MDAwMDAwMDAwMDEuMDAKZGVwdDAsMiwxLDgwMDAwMDAwMDAwMC4wMApkZXB0MCwzLDksNzE5NzAxNTYyNTA5LjU3CmRlcHQxLDEsNiw4MDAwMDAwMDAwMDEuMDAKZGVwdDEsMiwyLDgwMDAwMDAwMDAwMC4wMApkZXB0MSwzLDEwLDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDcsODAwMDAwMDAwMDAxLjAwCmRlcHQyLDIsMyw4MDAwMDAwMDAwMDAuMDAKZGVwdDIsMywxMSw3MTk3MDE1NjI1MDkuNTcK')
