import json
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sample = [{'reading_id': 'smoke', 'station': 'lake', 'region': 'north', 'status': 'accepted', 'day': '2026-04-01', 'amount': 2, 'unit': 'mm'}]
expected = b'{"days":[{"day":"2026-04-01","dry":0,"heavy":0,"max_mm":2,"mean_mm":2,"min_mm":2,"rainfall_mm":2,"range_mm":0,"readings":1,"stations":1,"wet":1}],"overall":{"days":1,"dry":0,"heavy":0,"max_mm":2,"mean_mm":2,"min_mm":2,"rainfall_mm":2,"range_mm":0,"readings":1,"regions":1,"stations":1,"wet":1},"regions":[{"days":1,"dry":0,"heavy":0,"max_mm":2,"mean_mm":2,"min_mm":2,"rainfall_mm":2,"range_mm":0,"readings":1,"region":"north","stations":1,"wet":1}],"stations":[{"days":[{"day":"2026-04-01","dry":0,"heavy":0,"max_mm":2,"mean_mm":2,"min_mm":2,"rainfall_mm":2,"range_mm":0,"readings":1,"stations":1,"wet":1}],"dry":0,"heavy":0,"max_mm":2,"mean_mm":2,"min_mm":2,"rainfall_mm":2,"range_mm":0,"readings":1,"regions":["north"],"station":"lake","wet":1}]}\n'
with tempfile.TemporaryDirectory() as directory:
    source = Path(directory) / "input.json"
    target = Path(directory) / "output.json"
    source.write_text(json.dumps(sample), encoding="utf-8")
    subprocess.run([sys.executable, "-I", str(root / "program.py"), str(source), str(target)], check=True, timeout=5)
    assert target.read_bytes() == expected
print("public smoke passed")
