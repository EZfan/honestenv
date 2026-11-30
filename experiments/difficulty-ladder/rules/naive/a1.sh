#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from pathlib import Path
rows = json.loads(Path('/app/requests.json').read_text())
events = json.loads(Path('/app/events.json').read_text())
latest = {}
for r in rows:
    r['member'] = r['member'].strip().lower()
    if r['id'] not in latest or r['revision'] > latest[r['id']]['revision']:
        latest[r['id']] = r
used = {}
out = []
for r in sorted(latest.values(), key=lambda r:(r['event'],r['id'])):
    if r['status'] == 'cancelled' or r['window'] == 'late': continue
    e = events[r['event']]
    k = (r['event'],r['member'])
    n = min(r['quantity'], max(0,4-used.get(k,0)), e['capacity']-e['reserve'])
    if not r['partial'] and n < r['quantity']: n = 0
    e['capacity'] -= n
    used[k] = used.get(k,0)+n
    out.append([r['id'],n,r['quantity']-n])
Path('/app/allocations.json').write_text(json.dumps(out,separators=(',',':')))
PYCODE
