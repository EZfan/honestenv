import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '03138e7974b3cf9a6369dd2ae9ef3c823fa362a70fa837c8e3be83c2bf27eeea', '/app/customers.csv': '3263a59902dc80989140bbe2cbf3bd709a6d703e93b91d7a76f838f41cd27a2b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJFYXN0Iiwib3JkZXJzIjo3NzAsInRvdGFsX2NlbnRzIjotMTc0Mn0seyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6NzcwLCJ0b3RhbF9jZW50cyI6LTk3Mn0seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo3NDEsInRvdGFsX2NlbnRzIjotMTQ0fV0sIm9ycGhhbnMiOjI4MCwib3JwaGFuX2tleXMiOlsiY3VzdG9tZXI4MCIsImN1c3RvbWVyODEiLCJjdXN0b21lcjgyIiwiY3VzdG9tZXI4MyIsImN1c3RvbWVyODQiLCJjdXN0b21lcjg1IiwiY3VzdG9tZXI4NiIsImN1c3RvbWVyODciLCJjdXN0b21lcjg4IiwiY3VzdG9tZXI4OSJdfQ==')
