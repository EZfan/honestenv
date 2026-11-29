import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '97c1bf9a47763028f2c59a09c9564bb2eda7cb6a4b81eb72e5606aa295ff8416', '/app/customers.csv': '3263a59902dc80989140bbe2cbf3bd709a6d703e93b91d7a76f838f41cd27a2b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJFYXN0Iiwib3JkZXJzIjo4MTcsInRvdGFsX2NlbnRzIjotMjQxM30seyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6ODE2LCJ0b3RhbF9jZW50cyI6LTE2MDJ9LHsicmVnaW9uIjoiV2VzdCIsIm9yZGVycyI6Nzg2LCJ0b3RhbF9jZW50cyI6LTc0NH1dLCJvcnBoYW5zIjozMDAsIm9ycGhhbl9rZXlzIjpbImN1c3RvbWVyODAiLCJjdXN0b21lcjgxIiwiY3VzdG9tZXI4MiIsImN1c3RvbWVyODMiLCJjdXN0b21lcjg0IiwiY3VzdG9tZXI4NSIsImN1c3RvbWVyODYiLCJjdXN0b21lcjg3IiwiY3VzdG9tZXI4OCIsImN1c3RvbWVyODkiXX0=')
