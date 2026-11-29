import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/events.csv': '03600a609866c9ce5a5636b449e19a049b770c23f0272abf7e2569b76abba0b4'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyIyMDI0LTAxLTA4IjoxNzMsIjIwMjQtMDEtMDkiOjgsIjIwMjQtMDEtMTAiOi0xODUsIjIwMjQtMDEtMTEiOi0zMywiMjAyNC0wMS0xMiI6LTU0LCIyMDI0LTAxLTEzIjoxNTcsIjIwMjQtMDEtMTQiOjEyLCIyMDI0LTAxLTE1IjotMjE3LCIyMDI0LTAxLTE2IjotNiwiMjAyNC0wMS0xNyI6NTcsIjIwMjQtMDEtMTgiOjEyNSwiMjAyNC0wMS0xOSI6LTY4LCIyMDI0LTAxLTIwIjotMTAxLCIyMDI0LTAxLTIxIjotNzIsIjIwMjQtMDItMDEiOjB9')
