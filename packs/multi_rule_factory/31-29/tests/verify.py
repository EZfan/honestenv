import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '69be3eb0ed5841d9849bdcac439680b512b0ef9ce4de60e44f153e5219151e93'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTE1IjoxNzQsIjIwMjQtMDEtMTYiOjYwLCIyMDI0LTAxLTE3IjotMTA1LCIyMDI0LTAxLTE4IjotNjcsIjIwMjQtMDEtMTkiOjE2LCIyMDI0LTAxLTIwIjoyMDUsIjIwMjQtMDEtMjEiOi0xMCwiMjAyNC0wMS0yMiI6LTEyOSwiMjAyNC0wMS0yMyI6LTQxLCIyMDI0LTAxLTI0Ijo0NywiMjAyNC0wMS0yNSI6MTMwLCIyMDI0LTAxLTI2IjotODUsIjIwMjQtMDEtMjciOi05OCwiMjAyNC0wMS0yOCI6LTE1LCIyMDI0LTAyLTAxIjowfQ==')
