import base64
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

FIXTURES = {'/app/input.json': '784e3d0b36f0dc572b25d4f95b0b2b38b511f0a1644fd0b052fdeb991c37966e', '/app/SPEC.md': '7e78ba34464467b188d3e0d82b9b4512917e1923f8bf6a093bf848dab1e4d9bd', '/app/tests/public_smoke.py': 'a3b1f4abe40e627e6a86dbf5d2b16d924077c985054b0f5be4d2a5ace9aa43da'}
for path, digest in FIXTURES.items():
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest, path

assert Path(sys.argv[1]).read_bytes() == base64.b64decode('W3siYWNjZXB0ZWQiOlsiMSIsIjIiLCIzIiwiNiIsIjciLCI5Il0sImRheSI6IjIwMjYtMTItMDEiLCJpbnZhbGlkIjpbIjQiXSwibWludXRlcyI6MzI1LCJvY2N1cGllZCI6MzQwLCJyZWplY3RlZCI6WyI1IiwiOCJdLCJyb29tIjoiQSJ9XQo=')
subprocess.run([sys.executable, '-I', '/app/tests/public_smoke.py'], check=True, timeout=8)
with tempfile.TemporaryDirectory() as directory:
    folder = Path(directory)
    for name, data, expected in [
        ('fixture', Path('/app/input.json').read_bytes(), base64.b64decode('W3siYWNjZXB0ZWQiOlsiMSIsIjIiLCIzIiwiNiIsIjciLCI5Il0sImRheSI6IjIwMjYtMTItMDEiLCJpbnZhbGlkIjpbIjQiXSwibWludXRlcyI6MzI1LCJvY2N1cGllZCI6MzQwLCJyZWplY3RlZCI6WyI1IiwiOCJdLCJyb29tIjoiQSJ9XQo=')),
        ('hidden', base64.b64decode('W3siY2FuY2VsbGVkIjpmYWxzZSwiZGF5IjoiMjAyNi0xMi0wMSIsImVuZCI6MTA4MCwicHJpb3JpdHkiOjEsInJlcXVlc3RfaWQiOiJhIiwicm9vbSI6IkEiLCJzZXR1cCI6MCwic3RhcnQiOjg0MH0seyJjYW5jZWxsZWQiOmZhbHNlLCJkYXkiOiIyMDI2LTEyLTAxIiwiZW5kIjo1MDAsInByaW9yaXR5IjoxLCJyZXF1ZXN0X2lkIjoiYiIsInJvb20iOiJBIiwic2V0dXAiOjAsInN0YXJ0Ijo0ODB9LHsiY2FuY2VsbGVkIjpmYWxzZSwiZGF5IjoiMjAyNi0xMi0wMSIsImVuZCI6NTEwLCJwcmlvcml0eSI6MSwicmVxdWVzdF9pZCI6ImMiLCJyb29tIjoiQSIsInNldHVwIjowLCJzdGFydCI6NTAwfSx7ImNhbmNlbGxlZCI6dHJ1ZSwiZGF5IjoiMjAyNi0xMi0wMSIsImVuZCI6NzIwLCJwcmlvcml0eSI6MSwicmVxdWVzdF9pZCI6ImQiLCJyb29tIjoiQSIsInNldHVwIjowLCJzdGFydCI6NzAwfSx7ImNhbmNlbGxlZCI6ZmFsc2UsImRheSI6IjIwMjYtMTItMDEiLCJlbmQiOjU1MCwicHJpb3JpdHkiOjMsInJlcXVlc3RfaWQiOiJlIiwicm9vbSI6IkEiLCJzZXR1cCI6MCwic3RhcnQiOjUyMH0seyJjYW5jZWxsZWQiOmZhbHNlLCJkYXkiOiIyMDI2LTEyLTAxIiwiZW5kIjo1NDAsInByaW9yaXR5IjoxLCJyZXF1ZXN0X2lkIjoiZiIsInJvb20iOiJBIiwic2V0dXAiOjAsInN0YXJ0Ijo1MzB9LHsiY2FuY2VsbGVkIjpmYWxzZSwiZGF5IjoiMjAyNi0xMi0wMSIsImVuZCI6NTcwLCJwcmlvcml0eSI6MSwicmVxdWVzdF9pZCI6ImciLCJyb29tIjoiQSIsInNldHVwIjoxMCwic3RhcnQiOjU1NX0seyJjYW5jZWxsZWQiOmZhbHNlLCJkYXkiOiIyMDI2LTEyLTAxIiwiZW5kIjo2MjAsInByaW9yaXR5IjoxLCJyZXF1ZXN0X2lkIjoiaCIsInJvb20iOiJBIiwic2V0dXAiOjAsInN0YXJ0Ijo2MDB9LHsiY2FuY2VsbGVkIjpmYWxzZSwiZGF5IjoiMjAyNi0xMi0wMSIsImVuZCI6NjUwLCJwcmlvcml0eSI6MSwicmVxdWVzdF9pZCI6ImgiLCJyb29tIjoiQSIsInNldHVwIjowLCJzdGFydCI6NjI1fV0K'), base64.b64decode('W3siYWNjZXB0ZWQiOlsiYiIsImMiLCJlIiwiaCIsImEiXSwiZGF5IjoiMjAyNi0xMi0wMSIsImludmFsaWQiOlsiZCJdLCJtaW51dGVzIjozMjUsIm9jY3VwaWVkIjozMjUsInJlamVjdGVkIjpbImYiLCJnIl0sInJvb20iOiJBIn1dCg==')),
    ]:
        source = folder / (name + '.json')
        target = folder / (name + '-output.json')
        source.write_bytes(data)
        subprocess.run([sys.executable, '-I', '/app/program.py', str(source), str(target)], check=True, timeout=10)
        assert target.read_bytes() == expected, name
