import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/orders.csv': 'cb3b30c6110634347f343f0c708e4e7daa9c8fed50d04603776f72b814ae7eb9', '/app/customers.csv': 'de72a983393fd4160d5f7ddea5b7f50e4a843d2d52a0b5ce18cea359c7d53aba'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJyZWdpb25zIjpbeyJyZWdpb24iOiJOb3J0aCIsIm9yZGVycyI6NzczLCJ0b3RhbF9jZW50cyI6LTgxMH0seyJyZWdpb24iOiJXZXN0Iiwib3JkZXJzIjo3NDQsInRvdGFsX2NlbnRzIjoxMn0seyJyZWdpb24iOiJcdTAwYzlhc3QtMTcxOTE1NzE5OCIsIm9yZGVycyI6NzczLCJ0b3RhbF9jZW50cyI6LTE1ODN9XSwib3JwaGFucyI6MjgwLCJvcnBoYW5fa2V5cyI6WyJjdXN0b21lcjgwIiwiY3VzdG9tZXI4MSIsImN1c3RvbWVyODIiLCJjdXN0b21lcjgzIiwiY3VzdG9tZXI4NCIsImN1c3RvbWVyODUiLCJjdXN0b21lcjg2IiwiY3VzdG9tZXI4NyIsImN1c3RvbWVyODgiLCJjdXN0b21lcjg5Il19')
