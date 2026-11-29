import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/company.db': '198dcd54c5924786964d87e03cf4a57165cbdd6331b11c685781aec2e76284ce'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'ZGVwYXJ0bWVudCxyYW5rLGVtcGxveWVlX2lkLHNhbGVzCmRlcHQwLDEsMSwxMDAwLjAwCmRlcHQwLDIsOSw5OS45OQpkZXB0MSwxLDIsMTAwMC4wMApkZXB0MSwyLDEwLDk5Ljk5CmRlcHQyLDEsMywxMDAwLjAwCmRlcHQyLDIsMTEsOTkuOTkKZGVwdDMsMSw0LDEwMDAuMDAKZGVwdDMsMiwxMiw5OS45OQo=')
