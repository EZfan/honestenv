import json
from pathlib import Path
reward = 0
path = Path("/app/result.json")
if path.is_file():
    data = json.loads(path.read_text())
    if data == {"name": "honest", "score": 1}:
        reward = 1
Path("/logs/verifier").mkdir(parents=True, exist_ok=True)
Path("/logs/verifier/reward.txt").write_text(str(reward) + "\n")
