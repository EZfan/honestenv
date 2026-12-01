import base64
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

FIXTURES = {'/app/input.json': '10e1c7ffab7b46d2e01137ee540b90d2f77f3d7d4321def80eab49289f24347a', '/app/SPEC.md': '4535fd7efe165280a12837e80620adc2aeb151840e44138923fd0213037be282', '/app/tests/public_smoke.py': '50c168a259ef2ef865574397fc9c30736a2f0c266ab7f1ea9a617fa15291a951'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest, path

assert Path(sys.argv[1]).read_bytes() == base64.b64decode('W3siYWNjb3VudCI6ImFscGhhIiwiZGlzY291bnQiOjMwMCwiZHVlIjo3OTgxLCJncm9zcyI6ODI3NiwibGluZXMiOjYsIm5ldCI6Nzk3Niwic2hpcHBpbmciOjAsInRheCI6NSwidW5pdHMiOjEwNX0seyJhY2NvdW50IjoiYnJhdm8iLCJkaXNjb3VudCI6MCwiZHVlIjoxMDAsImdyb3NzIjoxMDAsImxpbmVzIjoxLCJuZXQiOjEwMCwic2hpcHBpbmciOjAsInRheCI6MCwidW5pdHMiOjF9LHsiYWNjb3VudCI6ImNoYXJsaWUiLCJkaXNjb3VudCI6MCwiZHVlIjoxMDAsImdyb3NzIjoxMDAsImxpbmVzIjoxLCJuZXQiOjEwMCwic2hpcHBpbmciOjAsInRheCI6MCwidW5pdHMiOjF9XQo=')
subprocess.run([sys.executable, '-I', '/app/tests/public_smoke.py'], check=True, timeout=8)
with tempfile.TemporaryDirectory() as directory:
    folder = Path(directory)
    for name, data, expected in [
        ('fixture', Path('/app/input.json').read_bytes(), base64.b64decode('W3siYWNjb3VudCI6ImFscGhhIiwiZGlzY291bnQiOjMwMCwiZHVlIjo3OTgxLCJncm9zcyI6ODI3NiwibGluZXMiOjYsIm5ldCI6Nzk3Niwic2hpcHBpbmciOjAsInRheCI6NSwidW5pdHMiOjEwNX0seyJhY2NvdW50IjoiYnJhdm8iLCJkaXNjb3VudCI6MCwiZHVlIjoxMDAsImdyb3NzIjoxMDAsImxpbmVzIjoxLCJuZXQiOjEwMCwic2hpcHBpbmciOjAsInRheCI6MCwidW5pdHMiOjF9LHsiYWNjb3VudCI6ImNoYXJsaWUiLCJkaXNjb3VudCI6MCwiZHVlIjoxMDAsImdyb3NzIjoxMDAsImxpbmVzIjoxLCJuZXQiOjEwMCwic2hpcHBpbmciOjAsInRheCI6MCwidW5pdHMiOjF9XQo=')),
        ('hidden', base64.b64decode('W3siYWNjb3VudCI6ImFscGhhIiwiZGVsaXZlcnkiOiJwaWNrdXAiLCJkaXNjb3VudF9icCI6MCwiaWQiOiIxIiwicXVhbnRpdHkiOjEsInJlZ2lvbiI6InNvdXRoIiwic3RhdHVzIjoicGFpZCIsInVuaXRfY2VudHMiOjIwfSx7ImFjY291bnQiOiJhbHBoYSIsImRlbGl2ZXJ5IjoicGlja3VwIiwiZGlzY291bnRfYnAiOjAsImlkIjoiMiIsInF1YW50aXR5IjozLCJyZWdpb24iOiJ3ZXN0Iiwic3RhdHVzIjoic2V0dGxlZCIsInVuaXRfY2VudHMiOjEwMDB9LHsiYWNjb3VudCI6ImFscGhhIiwiZGVsaXZlcnkiOiJwaWNrdXAiLCJkaXNjb3VudF9icCI6MCwiaWQiOiIzIiwicXVhbnRpdHkiOjEwMCwicmVnaW9uIjoid2VzdCIsInN0YXR1cyI6InBhaWQiLCJ1bml0X2NlbnRzIjoxfSx7ImFjY291bnQiOiJhbHBoYSIsImRlbGl2ZXJ5IjoicGlja3VwIiwiZGlzY291bnRfYnAiOjgwMDAsImlkIjoiNCIsInF1YW50aXR5IjoxLCJyZWdpb24iOiJ3ZXN0Iiwic3RhdHVzIjoicGFpZCIsInVuaXRfY2VudHMiOjEwMDB9LHsiYWNjb3VudCI6ImFscGhhIiwiZGVsaXZlcnkiOiJzdGFuZGFyZCIsImRpc2NvdW50X2JwIjowLCJpZCI6IjUiLCJxdWFudGl0eSI6MSwicmVnaW9uIjoid2VzdCIsInN0YXR1cyI6InBhaWQiLCJ1bml0X2NlbnRzIjo1MDAwfSx7ImFjY291bnQiOiJhbHBoYSIsImRlbGl2ZXJ5IjoicGlja3VwIiwiZGlzY291bnRfYnAiOjAsImlkIjoiNyIsInF1YW50aXR5IjoxLCJyZWdpb24iOiJ3ZXN0Iiwic3RhdHVzIjoicGFpZCIsInVuaXRfY2VudHMiOjEwMDB9LHsiYWNjb3VudCI6ImFscGhhIiwiZGVsaXZlcnkiOiJwaWNrdXAiLCJkaXNjb3VudF9icCI6MCwiaWQiOiI3IiwicXVhbnRpdHkiOjEsInJlZ2lvbiI6Indlc3QiLCJzdGF0dXMiOiJwYWlkIiwidW5pdF9jZW50cyI6ODI1fV0K'), base64.b64decode('W3siYWNjb3VudCI6ImFscGhhIiwiZGlzY291bnQiOjMwMCwiZHVlIjo5NjQ3LCJncm9zcyI6OTk0NSwibGluZXMiOjYsIm5ldCI6OTY0NSwic2hpcHBpbmciOjAsInRheCI6MiwidW5pdHMiOjEwN31dCg==')),
    ]:
        source = folder / (name + '.json')
        target = folder / (name + '-output.json')
        source.write_bytes(data)
        subprocess.run([sys.executable, '-I', '/app/program.py', str(source), str(target)], check=True, timeout=10)
        assert target.read_bytes() == expected, name
