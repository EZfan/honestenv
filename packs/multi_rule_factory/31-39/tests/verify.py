import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '81d36d02830e175cd0b09d579a2d2993245a4d44113427f5b54883b1d5782aae', '/app/customers.csv': '3263a59902dc80989140bbe2cbf3bd709a6d703e93b91d7a76f838f41cd27a2b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJFYXN0Iiwib3JkZXJzIjo4NDAsInRvdGFsX2NlbnRzIjotMTQ0M30seyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6ODM5LCJ0b3RhbF9jZW50cyI6LTY4N30seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo4MDgsInRvdGFsX2NlbnRzIjoxMjd9XSwib3JwaGFucyI6MzEwLCJvcnBoYW5fa2V5cyI6WyJjdXN0b21lcjgwIiwiY3VzdG9tZXI4MSIsImN1c3RvbWVyODIiLCJjdXN0b21lcjgzIiwiY3VzdG9tZXI4NCIsImN1c3RvbWVyODUiLCJjdXN0b21lcjg2IiwiY3VzdG9tZXI4NyIsImN1c3RvbWVyODgiLCJjdXN0b21lcjg5Il19')
