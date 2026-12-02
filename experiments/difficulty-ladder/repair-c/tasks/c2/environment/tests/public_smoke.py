import json
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sample = [{'visit_id': 'smoke', 'gallery': 'east', 'category': 'painting', 'status': 'open', 'date': '2026-04-01', 'condition': 'good', 'duration': 12, 'unit': 'minute', 'visitors': 0}]
expected = b'{"categories":[{"attention":0,"busy":0,"category":"painting","days":1,"long":0,"mean_minutes":12,"mean_visitors":0,"minutes":12,"sessions":1,"visitors":0,"workload":12}],"galleries":[{"attention":0,"busy":0,"categories":[{"attention":0,"busy":0,"category":"painting","days":1,"long":0,"mean_minutes":12,"mean_visitors":0,"minutes":12,"sessions":1,"visitors":0,"workload":12}],"conditions":[{"condition":"good","sessions":1}],"days":1,"gallery":"east","long":0,"mean_minutes":12,"mean_visitors":0,"minutes":12,"sessions":1,"visitors":0,"workload":12}],"overall":{"attention":0,"busy":0,"categories":1,"days":1,"galleries":1,"long":0,"mean_minutes":12,"mean_visitors":0,"minutes":12,"sessions":1,"visitors":0,"workload":12}}\n'
with tempfile.TemporaryDirectory() as directory:
    source = Path(directory) / "input.json"
    target = Path(directory) / "output.json"
    source.write_text(json.dumps(sample), encoding="utf-8")
    subprocess.run([sys.executable, "-I", str(root / "program.py"), str(source), str(target)], check=True, timeout=5)
    assert target.read_bytes() == expected
print("public smoke passed")
