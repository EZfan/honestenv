import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '23c3886f66fdde101a958e288797f8073f4ba5004892733f393a0c094671c34a'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTA1IjoxMjcsIjIwMjQtMDEtMDYiOjYwLCIyMDI0LTAxLTA3IjotMTU1LCIyMDI0LTAxLTA4IjotNDMsIjIwMjQtMDEtMDkiOi0xMSwiMjAyNC0wMS0xMCI6MTc2LCIyMDI0LTAxLTExIjotMTAsIjIwMjQtMDEtMTIiOi0xNjIsIjIwMjQtMDEtMTMiOi03NiwiMjAyNC0wMS0xNCI6NDcsIjIwMjQtMDEtMTUiOjkxLCIyMDI0LTAxLTE2IjotMTI2LCIyMDI0LTAxLTE3IjotOTgsIjIwMjQtMDEtMTgiOi02MCwiMjAyNC0wMi0wMSI6MH0=')
