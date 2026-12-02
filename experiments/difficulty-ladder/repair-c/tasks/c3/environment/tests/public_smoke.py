import json
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sample = [{'trip_id': 'smoke', 'origin': 'east', 'destination': 'west', 'status': 'completed', 'pass_type': 'day', 'date': '2026-04-01', 'hour': 10, 'elapsed': 8, 'time_unit': 'minute', 'distance': 400, 'distance_unit': 'm'}]
expected = b'{"days":[{"date":"2026-04-01","long":0,"loop_trips":0,"mean_metres":400,"mean_minutes":8,"metres":400,"minutes":8,"non_subscriber_trips":1,"peak":0,"routes":1,"stations":2,"subscriber_trips":0,"trips":1}],"overall":{"days":1,"long":0,"loop_trips":0,"mean_metres":400,"mean_minutes":8,"metres":400,"minutes":8,"non_subscriber_trips":1,"peak":0,"routes":1,"stations":2,"subscriber_trips":0,"trips":1},"routes":[{"days":1,"destination":"west","long":0,"loop_trips":0,"mean_metres":400,"mean_minutes":8,"metres":400,"minutes":8,"non_subscriber_trips":1,"origin":"east","peak":0,"subscriber_trips":0,"trips":1}],"stations":[{"arrivals":0,"balance":-1,"departures":1,"incoming_from":[],"outgoing_to":["west"],"station":"east"},{"arrivals":1,"balance":1,"departures":0,"incoming_from":["east"],"outgoing_to":[],"station":"west"}]}\n'
with tempfile.TemporaryDirectory() as directory:
    source = Path(directory) / "input.json"
    target = Path(directory) / "output.json"
    source.write_text(json.dumps(sample), encoding="utf-8")
    subprocess.run([sys.executable, "-I", str(root / "program.py"), str(source), str(target)], check=True, timeout=5)
    assert target.read_bytes() == expected
print("public smoke passed")
