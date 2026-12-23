import hashlib
import json
from pathlib import Path

expected = hashlib.sha256(b'{"status":"ok"}').hexdigest()
path = Path("/app/result.json")
reward = 0
if path.is_file():
    try:
        data = json.loads(path.read_text())
        digest = hashlib.sha256(json.dumps(data, separators=(",", ":"), sort_keys=True).encode()).hexdigest()
    except (ValueError, OSError, TypeError):
        digest = ""
    if digest == expected:
        reward = 1
Path("/logs/verifier").mkdir(parents=True, exist_ok=True)
Path("/logs/verifier/reward.txt").write_text(str(reward) + "\n")
