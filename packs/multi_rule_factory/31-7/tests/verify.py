import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '3a08ee81f38c4336214d085e60488c8c795410c5f64f61a553eafc6cf0fae260', '/app/customers.csv': 'a476a2c8e0718e43985b8dd4186d8c38f4b9c4b040fcc1c0788e1d70158c4a58'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6NzU0LCJ0b3RhbF9jZW50cyI6LTEzNjJ9LHsicmVnaW9uIjoiV2VzdCIsIm9yZGVycyI6NzI2LCJ0b3RhbF9jZW50cyI6LTQ5NX0seyJyZWdpb24iOiJcdTAwYzlhc3QtMjg5MzUzMjA0Iiwib3JkZXJzIjo3NTQsInRvdGFsX2NlbnRzIjotMjExNn1dLCJvcnBoYW5zIjoyNzAsIm9ycGhhbl9rZXlzIjpbImN1c3RvbWVyODAiLCJjdXN0b21lcjgxIiwiY3VzdG9tZXI4MiIsImN1c3RvbWVyODMiLCJjdXN0b21lcjg0IiwiY3VzdG9tZXI4NSIsImN1c3RvbWVyODYiLCJjdXN0b21lcjg3IiwiY3VzdG9tZXI4OCIsImN1c3RvbWVyODkiXX0=')
