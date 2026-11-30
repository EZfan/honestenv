import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '090082d56359b3372f09896e4ac201135a46f63086faee99acb5ac8221ed7448', '/app/customers.csv': '9f8015e2a7ed10353378115dda36a7019456a8c4272d4a74feabd84b03a59f0b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6Nzg5LCJ0b3RhbF9jZW50cyI6LTQ0MX0seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo3NjAsInRvdGFsX2NlbnRzIjozNjd9LHsicmVnaW9uIjoiXHUwMGM5YXN0LTE1NzI3NjA3MDgiLCJvcmRlcnMiOjc5MCwidG90YWxfY2VudHMiOi0xMzE1fV0sIm9ycGhhbnMiOjI5MCwib3JwaGFuX2tleXMiOlsiY3VzdG9tZXI4MCIsImN1c3RvbWVyODEiLCJjdXN0b21lcjgyIiwiY3VzdG9tZXI4MyIsImN1c3RvbWVyODQiLCJjdXN0b21lcjg1IiwiY3VzdG9tZXI4NiIsImN1c3RvbWVyODciLCJjdXN0b21lcjg4IiwiY3VzdG9tZXI4OSJdfQ==')
