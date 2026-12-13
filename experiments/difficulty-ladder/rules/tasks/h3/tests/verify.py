import hashlib
import sys
from pathlib import Path

FIXTURES = {'/app/signals.json': 'b27e83711829c887f0de9372db21320866fbbbdbb68f16965452b717c92ec885'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)

output = Path(sys.argv[1])
expected = '308beb3c4648eb71ca3b67735fa2d2f3fe94fbe8bfcce0831425a7fb5f1eed20'
if not output.is_file():
    raise SystemExit('MISSING_OUTPUT')
if hashlib.sha256(output.read_bytes()).hexdigest() != expected:
    raise SystemExit('OUTPUT_MISMATCH')
