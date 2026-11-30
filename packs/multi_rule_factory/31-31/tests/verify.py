import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '8c5d53c6e26ab0ca7ead4b54b1c1cd3aff6121d051a9023685de0ba492634549', '/app/customers.csv': '209cf056b552d0e6cf9bf0bf74b94c390707cbff2df3091feef7af2e7abeebe4'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6NzI4LCJ0b3RhbF9jZW50cyI6LTE0NH0seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo3MDIsInRvdGFsX2NlbnRzIjo1OTd9LHsicmVnaW9uIjoiXHUwMGM5YXN0LTIwMTcwMjIyMDYiLCJvcmRlcnMiOjcyOSwidG90YWxfY2VudHMiOi05NjZ9XSwib3JwaGFucyI6MjYwLCJvcnBoYW5fa2V5cyI6WyJjdXN0b21lcjgwIiwiY3VzdG9tZXI4MSIsImN1c3RvbWVyODIiLCJjdXN0b21lcjgzIiwiY3VzdG9tZXI4NCIsImN1c3RvbWVyODUiLCJjdXN0b21lcjg2IiwiY3VzdG9tZXI4NyIsImN1c3RvbWVyODgiLCJjdXN0b21lcjg5Il19')
