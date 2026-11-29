import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': 'a0d9cb4f8f0942f65a952a5ebdb75c1bc2dfec49cb67b4775bf1c1546e5538be'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTA1IjoxMjcsIjIwMjQtMDEtMDYiOjYwLCIyMDI0LTAxLTA3IjotMTU1LCIyMDI0LTAxLTA4IjotNDMsIjIwMjQtMDEtMDkiOi0xMSwiMjAyNC0wMS0xMCI6MTc2LCIyMDI0LTAxLTExIjotMTAsIjIwMjQtMDEtMTIiOi0xNjIsIjIwMjQtMDEtMTMiOi03NiwiMjAyNC0wMS0xNCI6NDcsIjIwMjQtMDEtMTUiOjkxLCIyMDI0LTAxLTE2IjotMTI2LCIyMDI0LTAxLTE3IjotOTgsIjIwMjQtMDEtMTgiOi02MCwiMjAyNC0wMi0wMSI6MH0=')
