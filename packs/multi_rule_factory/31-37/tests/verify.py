import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '0d23091bfd91449e57b9ab86bb6741b381276d735e1e3d6e1230f9b62e6b6fef'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTA1IjoxMzUsIjIwMjQtMDEtMDYiOi0xLCIyMDI0LTAxLTA3IjotMTY1LCIyMDI0LTAxLTA4IjotMTM2LCIyMDI0LTAxLTA5IjotMjcsIjIwMjQtMDEtMTAiOjIxMywiMjAyNC0wMS0xMSI6LTI0LCIyMDI0LTAxLTEyIjotMTI1LCIyMDI0LTAxLTEzIjotMTUsIjIwMjQtMDEtMTQiOjUxLCIyMDI0LTAxLTE1IjoxNDYsIjIwMjQtMDEtMTYiOi0xNDIsIjIwMjQtMDEtMTciOi0xNzcsIjIwMjQtMDEtMTgiOjEzLCIyMDI0LTAyLTAxIjowfQ==')
