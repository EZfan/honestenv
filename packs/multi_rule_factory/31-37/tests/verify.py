import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '2b71569de22273311c5637f805f95f330fef456f3c0db122d879902f4dd1c94e'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTA1IjoxMzUsIjIwMjQtMDEtMDYiOi0xLCIyMDI0LTAxLTA3IjotMTY1LCIyMDI0LTAxLTA4IjotMTM2LCIyMDI0LTAxLTA5IjotMjcsIjIwMjQtMDEtMTAiOjIxMywiMjAyNC0wMS0xMSI6LTI0LCIyMDI0LTAxLTEyIjotMTI1LCIyMDI0LTAxLTEzIjotMTUsIjIwMjQtMDEtMTQiOjUxLCIyMDI0LTAxLTE1IjoxNDYsIjIwMjQtMDEtMTYiOi0xNDIsIjIwMjQtMDEtMTciOi0xNzcsIjIwMjQtMDEtMTgiOjEzLCIyMDI0LTAyLTAxIjowfQ==')
