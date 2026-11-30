import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '138157a3215ad4f986c6719930579ae08bd195df7c53afd3d2ff0b3a42627ac2'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQxLDEsNiw4MDAwMDAwMDAwMDEuMDAKZGVwdDEsMiwyLDgwMDAwMDAwMDAwMC4wMApkZXB0MSwzLDEwLDcxOTcwMTU2MjUwOS41NwpkZXB0MiwxLDcsODAwMDAwMDAwMDAxLjAwCmRlcHQyLDIsMyw4MDAwMDAwMDAwMDAuMDAKZGVwdDIsMywxMSw3MTk3MDE1NjI1MDkuNTcKImTDqXB0LDE2NTkxNjA2NjQiLDEsNSw4MDAwMDAwMDAwMDEuMDAKImTDqXB0LDE2NTkxNjA2NjQiLDIsMSw4MDAwMDAwMDAwMDAuMDAKImTDqXB0LDE2NTkxNjA2NjQiLDMsOSw3MTk3MDE1NjI1MDkuNTcK')
