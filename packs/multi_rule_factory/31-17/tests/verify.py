import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '4f6938bc9eed057149ca3a86109686a84f317b610dd18a78ad4b3c9937dd67b7'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTEwIjoxODksIjIwMjQtMDEtMTEiOi0xLCIyMDI0LTAxLTEyIjotMTg3LCIyMDI0LTAxLTEzIjotNzAsIjIwMjQtMDEtMTQiOi05LCIyMDI0LTAxLTE1IjoyMDksIjIwMjQtMDEtMTYiOi03OCwiMjAyNC0wMS0xNyI6LTIxOSwiMjAyNC0wMS0xOCI6LTEsIjIwMjQtMDEtMTkiOjE1LCIyMDI0LTAxLTIwIjo3NSwiMjAyNC0wMS0yMSI6LTEwMCwiMjAyNC0wMS0yMiI6LTE5NSwiMjAyNC0wMS0yMyI6LTI3LCIyMDI0LTAyLTAxIjowfQ==')
