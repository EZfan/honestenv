import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': 'ccb1dac6c7896bfd2e8b16bda56aa64fb55c9581e47031e175f78935aca59867'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTEwIjoxODksIjIwMjQtMDEtMTEiOi0xLCIyMDI0LTAxLTEyIjotMTg3LCIyMDI0LTAxLTEzIjotNzAsIjIwMjQtMDEtMTQiOi05LCIyMDI0LTAxLTE1IjoyMDksIjIwMjQtMDEtMTYiOi03OCwiMjAyNC0wMS0xNyI6LTIxOSwiMjAyNC0wMS0xOCI6LTEsIjIwMjQtMDEtMTkiOjE1LCIyMDI0LTAxLTIwIjo3NSwiMjAyNC0wMS0yMSI6LTEwMCwiMjAyNC0wMS0yMiI6LTE5NSwiMjAyNC0wMS0yMyI6LTI3LCIyMDI0LTAyLTAxIjowfQ==')
