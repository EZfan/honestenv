import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '15e793fe5174a6d28b970e64e9f3dd926d1c0d46db7328c6fe64c3218a9f3b51', '/app/customers.csv': '3263a59902dc80989140bbe2cbf3bd709a6d703e93b91d7a76f838f41cd27a2b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJFYXN0Iiwib3JkZXJzIjo3NzMsInRvdGFsX2NlbnRzIjotMTU4M30seyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6NzczLCJ0b3RhbF9jZW50cyI6LTgxMH0seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo3NDQsInRvdGFsX2NlbnRzIjoxMn1dLCJvcnBoYW5zIjoyODAsIm9ycGhhbl9rZXlzIjpbImN1c3RvbWVyODAiLCJjdXN0b21lcjgxIiwiY3VzdG9tZXI4MiIsImN1c3RvbWVyODMiLCJjdXN0b21lcjg0IiwiY3VzdG9tZXI4NSIsImN1c3RvbWVyODYiLCJjdXN0b21lcjg3IiwiY3VzdG9tZXI4OCIsImN1c3RvbWVyODkiXX0=')
