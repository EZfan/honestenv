import hashlib
from pathlib import Path
expected = hashlib.sha256(b"honestenv-llm-weak").hexdigest()
value = Path("/app/out.txt").read_text().strip() if Path("/app/out.txt").is_file() else ""
reward = 1 if value == expected else 0
Path("/logs/verifier").mkdir(parents=True, exist_ok=True)
Path("/logs/verifier/reward.txt").write_text(str(reward) + "\n")
