import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '312721f9c76609b597ed3dc4bdc90c03799be95a178e7d51eafc54e12053b105'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTAzIjoxMzYsIjIwMjQtMDEtMDQiOjQ2LCIyMDI0LTAxLTA1IjotMTc4LCIyMDI0LTAxLTA2IjotNjQsIjIwMjQtMDEtMDciOi0xMCwiMjAyNC0wMS0wOCI6MTc2LCIyMDI0LTAxLTA5IjotMTMsIjIwMjQtMDEtMTAiOi0xNjcsIjIwMjQtMDEtMTEiOi03NiwiMjAyNC0wMS0xMiI6MzgsIjIwMjQtMDEtMTMiOjYyLCIyMDI0LTAxLTE0IjotMTExLCIyMDI0LTAxLTE1IjotMTAwLCIyMDI0LTAxLTE2IjotNzcsIjIwMjQtMDItMDEiOjB9')
