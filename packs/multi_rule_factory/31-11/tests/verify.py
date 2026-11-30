import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '78c09c80a693356cc60f220ca796e170ee7cb8a18ea9dfc400aad607f1bfda93', '/app/customers.csv': '2e2e952a6961619871429ff788cf5ec5a6fb64252d54588c5f550938f70d44fa'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6NzcwLCJ0b3RhbF9jZW50cyI6LTk3Mn0seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo3NDEsInRvdGFsX2NlbnRzIjotMTQ0fSx7InJlZ2lvbiI6Ilx1MDBjOWFzdC0xMzk3NDkxOTc5Iiwib3JkZXJzIjo3NzAsInRvdGFsX2NlbnRzIjotMTc0Mn1dLCJvcnBoYW5zIjoyODAsIm9ycGhhbl9rZXlzIjpbImN1c3RvbWVyODAiLCJjdXN0b21lcjgxIiwiY3VzdG9tZXI4MiIsImN1c3RvbWVyODMiLCJjdXN0b21lcjg0IiwiY3VzdG9tZXI4NSIsImN1c3RvbWVyODYiLCJjdXN0b21lcjg3IiwiY3VzdG9tZXI4OCIsImN1c3RvbWVyODkiXX0=')
