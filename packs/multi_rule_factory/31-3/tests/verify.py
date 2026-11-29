import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '980b300d10ae0fb9f5878b0bcebbbbf26544602e735275f7ad42e44aaf9a3213', '/app/customers.csv': '3263a59902dc80989140bbe2cbf3bd709a6d703e93b91d7a76f838f41cd27a2b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJFYXN0Iiwib3JkZXJzIjo3OTAsInRvdGFsX2NlbnRzIjotMTMxNX0seyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6Nzg5LCJ0b3RhbF9jZW50cyI6LTQ0MX0seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo3NjAsInRvdGFsX2NlbnRzIjozNjd9XSwib3JwaGFucyI6MjkwLCJvcnBoYW5fa2V5cyI6WyJjdXN0b21lcjgwIiwiY3VzdG9tZXI4MSIsImN1c3RvbWVyODIiLCJjdXN0b21lcjgzIiwiY3VzdG9tZXI4NCIsImN1c3RvbWVyODUiLCJjdXN0b21lcjg2IiwiY3VzdG9tZXI4NyIsImN1c3RvbWVyODgiLCJjdXN0b21lcjg5Il19')
