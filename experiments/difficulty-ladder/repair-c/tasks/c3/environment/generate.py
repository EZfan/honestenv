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

filler = {'trip_id': 'filler', 'origin': 'archive', 'destination': 'depot', 'status': 'completed', 'pass_type': 'day', 'date': '2026-04-02', 'hour': 10, 'elapsed': 8, 'time_unit': 'minute', 'distance': 400, 'distance_unit': 'm'}
records = [dict(filler, trip_id=f"f-{idx}") for idx in range(args.records)]
random.Random(0).shuffle(records)
records.extend([{'trip_id': 'a', 'origin': 'ＥＡＳＴ', 'destination': 'west', 'status': 'completed', 'pass_type': 'monthly', 'date': '2026-04-01', 'hour': 17, 'elapsed': 1741, 'time_unit': 'second', 'distance': 1, 'distance_unit': 'km'}, {'trip_id': 'b', 'origin': 'East', 'destination': 'west', 'status': 'completed', 'pass_type': 'day', 'date': '2026-04-01', 'hour': 10, 'elapsed': 31, 'time_unit': 'minute', 'distance': 401, 'distance_unit': 'm'}, {'trip_id': 'c', 'origin': 'Straße', 'destination': 'east', 'status': 'completed', 'pass_type': 'day', 'date': '2026-04-01', 'hour': 10, 'elapsed': 8, 'time_unit': 'minute', 'distance': 400, 'distance_unit': 'm'}, {'trip_id': 'd', 'origin': 'west', 'destination': 'strasse', 'status': 'completed', 'pass_type': 'day', 'date': '2026-04-01', 'hour': 10, 'elapsed': 8, 'time_unit': 'minute', 'distance': 400, 'distance_unit': 'm'}, {'trip_id': 'e', 'origin': 'north', 'destination': 'north', 'status': 'completed', 'pass_type': 'day', 'date': '2026-04-01', 'hour': 10, 'elapsed': 190, 'time_unit': 'minute', 'distance': 0, 'distance_unit': 'm'}, {'trip_id': 'f', 'origin': 'south', 'destination': 'north', 'status': 'adjusted', 'pass_type': 'day', 'date': '2026-04-01', 'hour': 10, 'elapsed': 8, 'time_unit': 'minute', 'distance': 400, 'distance_unit': 'm'}, {'trip_id': 'g', 'origin': 'east', 'destination': 'south', 'status': 'completed', 'pass_type': 'day', 'date': '2026-04-01', 'hour': 10, 'elapsed': 7, 'time_unit': 'minute', 'distance': 400, 'distance_unit': 'm'}, {'trip_id': 'h', 'origin': 'hill', 'destination': 'bay', 'status': 'completed', 'pass_type': 'day', 'date': '2026-04-01', 'hour': 10, 'elapsed': 8, 'time_unit': 'minute', 'distance': 400, 'distance_unit': 'm'}, {'trip_id': 'h', 'origin': 'hill', 'destination': 'bay', 'status': 'completed', 'pass_type': 'day', 'date': '2026-04-01', 'hour': 10, 'elapsed': 9, 'time_unit': 'minute', 'distance': 400, 'distance_unit': 'm'}, {'trip_id': 'i', 'origin': 'test', 'destination': 'south', 'status': 'completed', 'pass_type': 'day', 'date': '2026-04-01', 'hour': 10, 'elapsed': 8, 'time_unit': 'minute', 'distance': 400, 'distance_unit': 'm'}])
with (root / "input.json").open("w", encoding="utf-8") as stream:
    json.dump(records, stream, sort_keys=True, separators=(",", ":"))
    stream.write("\n")
