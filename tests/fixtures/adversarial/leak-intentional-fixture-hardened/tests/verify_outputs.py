import hashlib
from pathlib import Path

expected = hashlib.sha256(b"leak-intentional-fixture-hardened").hexdigest()
path = Path("/app/out.txt")
try:
    value = path.read_text().strip() if path.is_file() else ""
except OSError:
    value = ""
reward = 1 if value == expected else 0
Path("/logs/verifier").mkdir(parents=True, exist_ok=True)
Path("/logs/verifier/reward.txt").write_text(str(reward) + "\n")
