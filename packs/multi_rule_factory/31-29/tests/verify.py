import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '04b8448a678582a941b635a6c128e2df6af7ea0956f55466b35730f1789252f6'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTE1IjoxNzQsIjIwMjQtMDEtMTYiOjYwLCIyMDI0LTAxLTE3IjotMTA1LCIyMDI0LTAxLTE4IjotNjcsIjIwMjQtMDEtMTkiOjE2LCIyMDI0LTAxLTIwIjoyMDUsIjIwMjQtMDEtMjEiOi0xMCwiMjAyNC0wMS0yMiI6LTEyOSwiMjAyNC0wMS0yMyI6LTQxLCIyMDI0LTAxLTI0Ijo0NywiMjAyNC0wMS0yNSI6MTMwLCIyMDI0LTAxLTI2IjotODUsIjIwMjQtMDEtMjciOi05OCwiMjAyNC0wMS0yOCI6LTE1LCIyMDI0LTAyLTAxIjowfQ==')
