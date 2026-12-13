import hashlib
import sys
from pathlib import Path

FIXTURES = {'/app/signals.json': 'b27e83711829c887f0de9372db21320866fbbbdbb68f16965452b717c92ec885'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)

output = Path(sys.argv[1])
expected = 'c55c7caf0a84b948326acb30c3232dd6a186c412cf534b986f3649f8d74a409d'
if not output.is_file():
    raise SystemExit('MISSING_OUTPUT')
if hashlib.sha256(output.read_bytes()).hexdigest() != expected:
    raise SystemExit('OUTPUT_MISMATCH')
