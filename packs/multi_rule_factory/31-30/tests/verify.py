import hashlib, sys
from pathlib import Path
FIXTURES = {'/app/latency.log': '3ca334ae2c732328025d400eb242fd82cdcfea5eb3dac16967d066951d87829d'}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
import base64
assert Path(sys.argv[1]).read_bytes() == base64.b64decode(b'eyJib3VuZGFyeS1oaWdoIjoxMDg3Niwic1x1MDBlOXJ2aWNlMCI6MTA4ODgsInNcdTAwZTlydmljZTEiOjEwODk0LCJzXHUwMGU5cnZpY2UyIjoxMDg5OCwic1x1MDBlOXJ2aWNlMyI6MTA4OTAsInNcdTAwZTlydmljZTQiOjEwOTA4LCJzXHUwMGU5cnZpY2U1IjoxMDg5OCwic1x1MDBlOXJ2aWNlNiI6MTA4OTIsInNcdTAwZTlydmljZTciOjEwODk4fQ==')
