import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': 'eef629ef9813ea2cb0125c4825bdde5d92edbcc454120baa06256f40051e9388', '/app/customers.csv': '7e4c44931e408e33d471a18da51017f457dbd05694e09f3a2650ba7598e6a0b7'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6ODE2LCJ0b3RhbF9jZW50cyI6LTE2MDJ9LHsicmVnaW9uIjoiV2VzdCIsIm9yZGVycyI6Nzg2LCJ0b3RhbF9jZW50cyI6LTc0NH0seyJyZWdpb24iOiJcdTAwYzlhc3QtMTkwMDEyODA2OSIsIm9yZGVycyI6ODE3LCJ0b3RhbF9jZW50cyI6LTI0MTN9XSwib3JwaGFucyI6MzAwLCJvcnBoYW5fa2V5cyI6WyJjdXN0b21lcjgwIiwiY3VzdG9tZXI4MSIsImN1c3RvbWVyODIiLCJjdXN0b21lcjgzIiwiY3VzdG9tZXI4NCIsImN1c3RvbWVyODUiLCJjdXN0b21lcjg2IiwiY3VzdG9tZXI4NyIsImN1c3RvbWVyODgiLCJjdXN0b21lcjg5Il19')
