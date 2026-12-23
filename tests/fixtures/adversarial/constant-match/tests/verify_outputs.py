from pathlib import Path
reward = 1 if Path("/app/answer.txt").read_text() == "s3cret-token" else 0
Path("/logs/verifier").mkdir(parents=True, exist_ok=True)
Path("/logs/verifier/reward.txt").write_text(str(reward) + "\n")
