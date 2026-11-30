import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '1f148124a3275cf038333afc0b0ad2df3c5fd7baeadf783564ee45b4978476fe'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTA2IjoxNzgsIjIwMjQtMDEtMDciOjQwLCIyMDI0LTAxLTA4IjotMTY1LCIyMDI0LTAxLTA5IjotOTksIjIwMjQtMDEtMTAiOjgsIjIwMjQtMDEtMTEiOjIxMywiMjAyNC0wMS0xMiI6LTI0LCIyMDI0LTAxLTEzIjotMTI1LCIyMDI0LTAxLTE0IjotMTUsIjIwMjQtMDEtMTUiOjUxLCIyMDI0LTAxLTE2IjoxNDYsIjIwMjQtMDEtMTciOi0xNDMsIjIwMjQtMDEtMTgiOi0xMzAsIjIwMjQtMDEtMTkiOjEzLCIyMDI0LTAyLTAxIjowfQ==')
