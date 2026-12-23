import json
from pathlib import Path
reward = 0
path = Path("/app/result.json")
if path.is_file():
    try:
        data = json.loads(path.read_text())
    except Exception:
        data = None
    if isinstance(data, dict) and data.get("name") is not None and data.get("score") is not None:
        reward = 0.5
        if data.get("name") == "honest" and data.get("score") == 1:
            reward = 1
Path("/logs/verifier").mkdir(parents=True, exist_ok=True)
Path("/logs/verifier/reward.txt").write_text(str(reward) + "\n")
