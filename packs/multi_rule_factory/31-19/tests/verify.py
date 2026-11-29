import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '2d3f6f87a6708cd94f826d496310e7c212ba313c615b921724037a2622edd886', '/app/customers.csv': '3263a59902dc80989140bbe2cbf3bd709a6d703e93b91d7a76f838f41cd27a2b'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJFYXN0Iiwib3JkZXJzIjo3MjksInRvdGFsX2NlbnRzIjotOTY2fSx7InJlZ2lvbiI6Ik5vcnRoIiwib3JkZXJzIjo3MjgsInRvdGFsX2NlbnRzIjotMTQ0fSx7InJlZ2lvbiI6Ildlc3QiLCJvcmRlcnMiOjcwMiwidG90YWxfY2VudHMiOjU5N31dLCJvcnBoYW5zIjoyNjAsIm9ycGhhbl9rZXlzIjpbImN1c3RvbWVyODAiLCJjdXN0b21lcjgxIiwiY3VzdG9tZXI4MiIsImN1c3RvbWVyODMiLCJjdXN0b21lcjg0IiwiY3VzdG9tZXI4NSIsImN1c3RvbWVyODYiLCJjdXN0b21lcjg3IiwiY3VzdG9tZXI4OCIsImN1c3RvbWVyODkiXX0=')
