import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '8b3932652811ea0da3e8b6e200ff2a307725e1aaf5007e3d861956f8b94255d3', '/app/customers.csv': 'd67b12c2118788781d78a286e5607228859f6fdff7bac5ee992bf8b0633a6f90'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6ODM5LCJ0b3RhbF9jZW50cyI6LTY4N30seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo4MDgsInRvdGFsX2NlbnRzIjoxMjd9LHsicmVnaW9uIjoiXHUwMGM5YXN0LTE5MTkzMjYzNzciLCJvcmRlcnMiOjg0MCwidG90YWxfY2VudHMiOi0xNDQzfV0sIm9ycGhhbnMiOjMxMCwib3JwaGFuX2tleXMiOlsiY3VzdG9tZXI4MCIsImN1c3RvbWVyODEiLCJjdXN0b21lcjgyIiwiY3VzdG9tZXI4MyIsImN1c3RvbWVyODQiLCJjdXN0b21lcjg1IiwiY3VzdG9tZXI4NiIsImN1c3RvbWVyODciLCJjdXN0b21lcjg4IiwiY3VzdG9tZXI4OSJdfQ==')
