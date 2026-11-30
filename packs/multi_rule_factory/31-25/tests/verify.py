import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': 'a42021bc4f943f69142c79616874b9c07b4c999ecec897d4d7e7cbd4ebea6b07'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTEyIjoxMzUsIjIwMjQtMDEtMTMiOi0xNCwiMjAyNC0wMS0xNCI6LTE3NiwiMjAyNC0wMS0xNSI6LTEzNiwiMjAyNC0wMS0xNiI6LTI3LCIyMDI0LTAxLTE3IjoyMTMsIjIwMjQtMDEtMTgiOi01NSwiMjAyNC0wMS0xOSI6LTE1NCwiMjAyNC0wMS0yMCI6LTE1LCIyMDI0LTAxLTIxIjoyNiwiMjAyNC0wMS0yMiI6MTIzLCIyMDI0LTAxLTIzIjotMTQyLCIyMDI0LTAxLTI0IjotMTk2LCIyMDI0LTAxLTI1IjotNCwiMjAyNC0wMi0wMSI6MH0=')
