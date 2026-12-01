import base64
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

FIXTURES = {'/app/input.json': '1258b3570ac4531858abc070607821d79092d85a9cd8b5f1132fbd3df4a6dd74', '/app/SPEC.md': 'c63e28ba90a19845c27907fa4e92062099351180438306248c90f522fd1d9256', '/app/tests/public_smoke.py': 'b8ad217b157d90353eee9c37c8bbba7f07afd601e45d10b069d82e957ff3454d'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest, path

assert Path(sys.argv[1]).read_bytes() == base64.b64decode('W3siZGlzY2FyZGVkIjo1LCJsb3RzIjp7fSwicmVjZWl2ZWQiOjE3LCJyZW1haW5pbmciOjAsInNoaXBwZWQiOjEyLCJzaG9ydGFnZSI6MTcsInNrdSI6Iml0ZW0ifSx7ImRpc2NhcmRlZCI6MCwibG90cyI6eyJBIjoxfSwicmVjZWl2ZWQiOjIsInJlbWFpbmluZyI6MSwic2hpcHBlZCI6MSwic2hvcnRhZ2UiOjAsInNrdSI6Im90aGVyIn1dCg==')
subprocess.run([sys.executable, '-I', '/app/tests/public_smoke.py'], check=True, timeout=8)
with tempfile.TemporaryDirectory() as directory:
    folder = Path(directory)
    for name, data, expected in [
        ('fixture', Path('/app/input.json').read_bytes(), base64.b64decode('W3siZGlzY2FyZGVkIjo1LCJsb3RzIjp7fSwicmVjZWl2ZWQiOjE3LCJyZW1haW5pbmciOjAsInNoaXBwZWQiOjEyLCJzaG9ydGFnZSI6MTcsInNrdSI6Iml0ZW0ifSx7ImRpc2NhcmRlZCI6MCwibG90cyI6eyJBIjoxfSwicmVjZWl2ZWQiOjIsInJlbWFpbmluZyI6MSwic2hpcHBlZCI6MSwic2hvcnRhZ2UiOjAsInNrdSI6Im90aGVyIn1dCg==')),
        ('hidden', base64.b64decode('W3siYW1vdW50IjoyLCJldmVudF9pZCI6ImEiLCJraW5kIjoicmVjZWl2ZSIsImxvdCI6IkEiLCJzZXF1ZW5jZSI6MCwic2t1Ijoib3RoZXIiLCJ1bml0IjoicGllY2UifSx7ImFtb3VudCI6MSwiZXZlbnRfaWQiOiJ6Iiwia2luZCI6InNoaXAiLCJsb3QiOiJBIiwic2VxdWVuY2UiOjAsInNrdSI6Im90aGVyIiwidW5pdCI6InBpZWNlIn0seyJhbW91bnQiOjEwMCwiZXZlbnRfaWQiOiI1Iiwia2luZCI6InNoaXAiLCJsb3QiOiJBIiwic2VxdWVuY2UiOjUsInNrdSI6Iml0ZW0iLCJ1bml0IjoicGllY2UifSx7ImFtb3VudCI6MjAsImV2ZW50X2lkIjoiNSIsImtpbmQiOiJzaGlwIiwibG90IjoiQSIsInNlcXVlbmNlIjo0LCJza3UiOiJpdGVtIiwidW5pdCI6InBpZWNlIn0seyJhbW91bnQiOjIwLCJldmVudF9pZCI6IjQiLCJraW5kIjoiZGlzY2FyZCIsImxvdCI6IkEiLCJzZXF1ZW5jZSI6Mywic2t1IjoiaXRlbSIsInVuaXQiOiJwaWVjZSJ9LHsiYW1vdW50Ijo3LCJldmVudF9pZCI6IjMiLCJraW5kIjoic2hpcCIsImxvdCI6IkEiLCJzZXF1ZW5jZSI6Miwic2t1IjoiaXRlbSIsInVuaXQiOiJwaWVjZSJ9LHsiYW1vdW50Ijo1LCJldmVudF9pZCI6IjIiLCJraW5kIjoicmVjZWl2ZSIsImxvdCI6IkIiLCJzZXF1ZW5jZSI6MSwic2t1IjoiaXRlbSIsInVuaXQiOiJwaWVjZSJ9LHsiYW1vdW50IjoxLCJldmVudF9pZCI6IjEiLCJraW5kIjoicmVjZWl2ZSIsImxvdCI6IkEiLCJzZXF1ZW5jZSI6MCwic2t1IjoiaXRlbSIsInVuaXQiOiJjYXNlIn0seyJhbW91bnQiOjEsImV2ZW50X2lkIjoiOCIsImtpbmQiOiJzaGlwIiwibG90IjoiQSIsInNlcXVlbmNlIjo2LCJza3UiOiJpdGVtIiwidW5pdCI6InBpZWNlIn1dCg=='), base64.b64decode('W3siZGlzY2FyZGVkIjo1LCJsb3RzIjp7fSwicmVjZWl2ZWQiOjE3LCJyZW1haW5pbmciOjAsInNoaXBwZWQiOjEyLCJzaG9ydGFnZSI6OTYsInNrdSI6Iml0ZW0ifSx7ImRpc2NhcmRlZCI6MCwibG90cyI6eyJBIjoxfSwicmVjZWl2ZWQiOjIsInJlbWFpbmluZyI6MSwic2hpcHBlZCI6MSwic2hvcnRhZ2UiOjAsInNrdSI6Im90aGVyIn1dCg==')),
    ]:
        source = folder / (name + '.json')
        target = folder / (name + '-output.json')
        source.write_bytes(data)
        subprocess.run([sys.executable, '-I', '/app/program.py', str(source), str(target)], check=True, timeout=10)
        assert target.read_bytes() == expected, name
