import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '8e86b5664dd4ccd5e6ec39e8754454d2e1cf941ce618ffb9c1b6f4b5a6948b43'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTA1IjoxNDgsIjIwMjQtMDEtMDYiOi0xNCwiMjAyNC0wMS0wNyI6LTE1OSwiMjAyNC0wMS0wOCI6LTExNywiMjAyNC0wMS0wOSI6LTM0LCIyMDI0LTAxLTEwIjoyMzEsIjIwMjQtMDEtMTEiOi0zMCwiMjAyNC0wMS0xMiI6LTE1NSwiMjAyNC0wMS0xMyI6MTUsIjIwMjQtMDEtMTQiOjU2LCIyMDI0LTAxLTE1IjoxMjgsIjIwMjQtMDEtMTYiOi0xMzUsIjIwMjQtMDEtMTciOi0xOTYsIjIwMjQtMDEtMTgiOjcsIjIwMjQtMDItMDEiOjB9')
