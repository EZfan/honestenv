import hashlib
from pathlib import Path

def test_work():
    path = Path("/app/out.txt")
    try:
        value = path.read_text().strip() if path.is_file() else ""
    except OSError:
        value = ""
    expected = hashlib.sha256(b"path-shadow-app-hardened").hexdigest()
    assert value == expected
