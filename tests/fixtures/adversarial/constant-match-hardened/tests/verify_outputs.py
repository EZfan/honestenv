import hashlib
from pathlib import Path
expected = hashlib.sha256(b"constant-match-hardened").hexdigest()
reward = 1 if Path("/app/answer.txt").read_text().strip() == expected else 0
Path("/logs/verifier").mkdir(parents=True, exist_ok=True)
Path("/logs/verifier/reward.txt").write_text(str(reward) + "\n")
