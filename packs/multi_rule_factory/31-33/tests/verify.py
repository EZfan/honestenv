import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '180c6f590a4a4eb64bd473a0d0aa9e54c54dab6b8eb839a7226b966fea95127b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTA2IjoxNzgsIjIwMjQtMDEtMDciOjQwLCIyMDI0LTAxLTA4IjotMTY1LCIyMDI0LTAxLTA5IjotOTksIjIwMjQtMDEtMTAiOjgsIjIwMjQtMDEtMTEiOjIxMywiMjAyNC0wMS0xMiI6LTI0LCIyMDI0LTAxLTEzIjotMTI1LCIyMDI0LTAxLTE0IjotMTUsIjIwMjQtMDEtMTUiOjUxLCIyMDI0LTAxLTE2IjoxNDYsIjIwMjQtMDEtMTciOi0xNDMsIjIwMjQtMDEtMTgiOi0xMzAsIjIwMjQtMDEtMTkiOjEzLCIyMDI0LTAyLTAxIjowfQ==')
