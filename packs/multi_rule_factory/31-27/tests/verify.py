import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '0c9465c1f764c0922dd11ec94a33d1a1a0ba4df2a68bef7c55c54acc51213a13', '/app/customers.csv': '21bc43a22d09d48aea43279bd8c9c53a4da46908f7582c2f2368686b2717fb2e'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6Nzc1LCJ0b3RhbF9jZW50cyI6LTY4N30seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo3NDcsInRvdGFsX2NlbnRzIjoxOTV9LHsicmVnaW9uIjoiXHUwMGM5YXN0LTE2ODE3MzI1MjQiLCJvcmRlcnMiOjc3NSwidG90YWxfY2VudHMiOi0xNDYyfV0sIm9ycGhhbnMiOjI4MCwib3JwaGFuX2tleXMiOlsiY3VzdG9tZXI4MCIsImN1c3RvbWVyODEiLCJjdXN0b21lcjgyIiwiY3VzdG9tZXI4MyIsImN1c3RvbWVyODQiLCJjdXN0b21lcjg1IiwiY3VzdG9tZXI4NiIsImN1c3RvbWVyODciLCJjdXN0b21lcjg4IiwiY3VzdG9tZXI4OSJdfQ==')
