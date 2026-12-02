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

filler = {'reading_id': 'filler', 'station': 'archive', 'region': 'plain', 'status': 'accepted', 'day': '2026-04-02', 'amount': 2, 'unit': 'mm'}
records = [dict(filler, reading_id=f"f-{idx}") for idx in range(args.records)]
random.Random(0).shuffle(records)
records.extend([{'reading_id': 'a', 'station': 'ＬＡＫＥ', 'region': 'north', 'status': 'accepted', 'day': '2026-04-01', 'amount': 1, 'unit': 'mm'}, {'reading_id': 'b', 'station': 'Lake', 'region': 'north', 'status': 'accepted', 'day': '2026-04-01', 'amount': 2, 'unit': 'mm'}, {'reading_id': 'c', 'station': 'Straße', 'region': 'north', 'status': 'accepted', 'day': '2026-04-01', 'amount': 3, 'unit': 'mm'}, {'reading_id': 'd', 'station': 'strasse', 'region': 'north', 'status': 'accepted', 'day': '2026-04-01', 'amount': 4, 'unit': 'mm'}, {'reading_id': 'e', 'station': 'Elm', 'region': 'north', 'status': 'accepted', 'day': '2026-04-01', 'amount': 1, 'unit': 'cm'}, {'reading_id': 'f', 'station': 'Fir', 'region': 'north', 'status': 'accepted', 'day': '2026-04-01', 'amount': 10, 'unit': 'mm'}, {'reading_id': 'g', 'station': 'Oak', 'region': 'north', 'status': 'reviewed', 'day': '2026-04-01', 'amount': 3, 'unit': 'mm'}, {'reading_id': 'h', 'station': 'Sea', 'region': 'north', 'status': 'accepted', 'day': '2026-04-01', 'amount': 7, 'unit': 'mm'}, {'reading_id': 'h', 'station': 'Sea', 'region': 'north', 'status': 'accepted', 'day': '2026-04-01', 'amount': 8, 'unit': 'mm'}, {'reading_id': 'i', 'station': 'Garden', 'region': 'north', 'status': 'rejected', 'day': '2026-04-01', 'amount': 100, 'unit': 'mm'}])
with (root / "input.json").open("w", encoding="utf-8") as stream:
    json.dump(records, stream, sort_keys=True, separators=(",", ":"))
    stream.write("\n")
