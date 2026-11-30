import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': '10f731f9458a7288150e8806c85f9a77a08243306f886e89015e81c81f6f4bc0', '/app/customers.csv': 'cc13382b232f1513f8e17a7bb94276a2d1d536e2c7803e331a271dbc4ac2159a'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6NzI4LCJ0b3RhbF9jZW50cyI6LTE0NH0seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo3MDIsInRvdGFsX2NlbnRzIjo1OTd9LHsicmVnaW9uIjoiXHUwMGM5YXN0LTEyNjg0ODYzNjkiLCJvcmRlcnMiOjcyOSwidG90YWxfY2VudHMiOi05NjZ9XSwib3JwaGFucyI6MjYwLCJvcnBoYW5fa2V5cyI6WyJjdXN0b21lcjgwIiwiY3VzdG9tZXI4MSIsImN1c3RvbWVyODIiLCJjdXN0b21lcjgzIiwiY3VzdG9tZXI4NCIsImN1c3RvbWVyODUiLCJjdXN0b21lcjg2IiwiY3VzdG9tZXI4NyIsImN1c3RvbWVyODgiLCJjdXN0b21lcjg5Il19')
