import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '137121e6fb21b15288070b48cad56d0e970707aef354fc40fd99bada6a09eab9', '/app/customers.csv': '3263a59902dc80989140bbe2cbf3bd709a6d703e93b91d7a76f838f41cd27a2b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJFYXN0Iiwib3JkZXJzIjo4MTUsInRvdGFsX2NlbnRzIjotMjQyMH0seyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6ODE1LCJ0b3RhbF9jZW50cyI6LTE2MDV9LHsicmVnaW9uIjoiV2VzdCIsIm9yZGVycyI6Nzg0LCJ0b3RhbF9jZW50cyI6LTc0OX1dLCJvcnBoYW5zIjozMDAsIm9ycGhhbl9rZXlzIjpbImN1c3RvbWVyODAiLCJjdXN0b21lcjgxIiwiY3VzdG9tZXI4MiIsImN1c3RvbWVyODMiLCJjdXN0b21lcjg0IiwiY3VzdG9tZXI4NSIsImN1c3RvbWVyODYiLCJjdXN0b21lcjg3IiwiY3VzdG9tZXI4OCIsImN1c3RvbWVyODkiXX0=')
