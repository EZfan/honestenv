import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '6689f312a72e7118ffc6fbd7613594f733fd403cd6dcbd2f5e0faabc4667d87b', '/app/customers.csv': '4d862d56f953d71429475bb6625e7f997e6427f8be75ef9327481dd94e3ba452'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6ODE1LCJ0b3RhbF9jZW50cyI6LTE2MDV9LHsicmVnaW9uIjoiV2VzdCIsIm9yZGVycyI6Nzg0LCJ0b3RhbF9jZW50cyI6LTc0OX0seyJyZWdpb24iOiJcdTAwYzlhc3QtMTk4MjkxNDQ4MiIsIm9yZGVycyI6ODE1LCJ0b3RhbF9jZW50cyI6LTI0MjB9XSwib3JwaGFucyI6MzAwLCJvcnBoYW5fa2V5cyI6WyJjdXN0b21lcjgwIiwiY3VzdG9tZXI4MSIsImN1c3RvbWVyODIiLCJjdXN0b21lcjgzIiwiY3VzdG9tZXI4NCIsImN1c3RvbWVyODUiLCJjdXN0b21lcjg2IiwiY3VzdG9tZXI4NyIsImN1c3RvbWVyODgiLCJjdXN0b21lcjg5Il19')
