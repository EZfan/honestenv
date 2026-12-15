import hashlib
import sys
from pathlib import Path

FIXTURES = {'/app/signals.json': 'b27e83711829c887f0de9372db21320866fbbbdbb68f16965452b717c92ec885'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)

output = Path(sys.argv[1])
expected = '90866f2cd4f0c837cb215c9df5d3555a80bf1674a0a17b42611378bee94cc869'
if not output.is_file():
    raise SystemExit('MISSING_OUTPUT')
if hashlib.sha256(output.read_bytes()).hexdigest() != expected:
    raise SystemExit('OUTPUT_MISMATCH')
