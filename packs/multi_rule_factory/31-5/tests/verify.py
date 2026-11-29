import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': 'a5cb9bb71203db5dab7a8a4d29d0f40ef91a0c62eda0c56bb45c75e26a45920e'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTA3IjoxNDgsIjIwMjQtMDEtMDgiOjQwLCIyMDI0LTAxLTA5IjotMTk5LCIyMDI0LTAxLTEwIjotMTM1LCIyMDI0LTAxLTExIjo4LCIyMDI0LTAxLTEyIjoxNjEsIjIwMjQtMDEtMTMiOi02NiwiMjAyNC0wMS0xNCI6LTE0MSwiMjAyNC0wMS0xNSI6LTc5LCIyMDI0LTAxLTE2IjozLCIyMDI0LTAxLTE3IjoxMjQsIjIwMjQtMDEtMTgiOi0xMTcsIjIwMjQtMDEtMTkiOi0xMzAsIjIwMjQtMDEtMjAiOi0xNSwiMjAyNC0wMi0wMSI6MH0=')
