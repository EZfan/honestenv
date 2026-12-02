import argparse
import json
import random
import shutil
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--records", type=int, default=200000)
parser.add_argument("--root", type=Path, default=Path("/app"))
args = parser.parse_args()
root = args.root
root.mkdir(parents=True, exist_ok=True)
(root / "tests").mkdir(exist_ok=True)
here = Path(__file__).resolve().parent
for name in ("program.py", "SPEC.md", "tests/public_smoke.py"):
    shutil.copyfile(here / name, root / name)

filler = {'visit_id': 'filler', 'gallery': 'archive', 'category': 'study', 'status': 'open', 'date': '2026-04-02', 'condition': 'good', 'duration': 12, 'unit': 'minute', 'visitors': 0}
records = [dict(filler, visit_id=f"f-{idx}") for idx in range(args.records)]
random.Random(0).shuffle(records)
records.extend([{'visit_id': 'a', 'gallery': 'east', 'category': 'ＰＡＩＮＴＩＮＧ', 'status': 'open', 'date': '2026-04-01', 'condition': 'fair', 'duration': 1, 'unit': 'hour', 'visitors': 20}, {'visit_id': 'b', 'gallery': 'east', 'category': 'Painting', 'status': 'open', 'date': '2026-04-01', 'condition': 'good', 'duration': 61, 'unit': 'minute', 'visitors': 21}, {'visit_id': 'c', 'gallery': 'east', 'category': 'Straße', 'status': 'open', 'date': '2026-04-01', 'condition': 'good', 'duration': 8, 'unit': 'minute', 'visitors': 0}, {'visit_id': 'd', 'gallery': 'east', 'category': 'strasse', 'status': 'open', 'date': '2026-04-01', 'condition': 'good', 'duration': 9, 'unit': 'minute', 'visitors': 0}, {'visit_id': 'e', 'gallery': 'west', 'category': 'painting', 'status': 'open', 'date': '2026-04-01', 'condition': 'good', 'duration': 240, 'unit': 'minute', 'visitors': 100}, {'visit_id': 'f', 'gallery': 'north', 'category': 'painting', 'status': 'archived', 'date': '2026-04-01', 'condition': 'good', 'duration': 10, 'unit': 'minute', 'visitors': 5}, {'visit_id': 'g', 'gallery': 'south', 'category': 'painting', 'status': 'open', 'date': '2026-04-01', 'condition': 'good', 'duration': 25, 'unit': 'minute', 'visitors': 0}, {'visit_id': 'h', 'gallery': 'south', 'category': 'painting', 'status': 'open', 'date': '2026-04-01', 'condition': 'good', 'duration': 12, 'unit': 'minute', 'visitors': 0}, {'visit_id': 'h', 'gallery': 'south', 'category': 'painting', 'status': 'open', 'date': '2026-04-01', 'condition': 'good', 'duration': 15, 'unit': 'minute', 'visitors': 0}, {'visit_id': 'i', 'gallery': 'south2', 'category': 'painting', 'status': 'open', 'date': '2026-04-01', 'condition': 'good', 'duration': 40, 'unit': 'minute', 'visitors': 0}])
with (root / "input.json").open("w", encoding="utf-8") as stream:
    json.dump(records, stream, sort_keys=True, separators=(",", ":"))
    stream.write("\n")
