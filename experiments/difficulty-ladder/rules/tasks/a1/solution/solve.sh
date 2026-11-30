#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from collections import defaultdict
from pathlib import Path
rows = json.loads(Path('/app/requests.json').read_text())
events = json.loads(Path('/app/events.json').read_text())
latest = {}
for row in rows:
    row['member'] = row['member'].strip().lower()
    ident = row['id']
    if ident not in latest or row['revision'] > latest[ident]['revision']:
        latest[ident] = row
active = []
for row in latest.values():
    if row['status'] == 'cancelled':
        continue
    if row['window'] == 'late' and row['tier'] != 'vip':
        continue
    active.append(row)
active.sort(key=lambda r: (r['event'], r['tier'] != 'vip', r['id']))
used = defaultdict(int)
result = []
for row in active:
    event = row['event']
    vip = row['tier'] == 'vip'
    member = (event, row['member'])
    quantity = row['quantity']
    capacity = events[event]['capacity']
    reserve = events[event]['reserve']
    allowance = max(0, 4 - used[member])
    available = capacity if vip else capacity - reserve
    granted = min(quantity, allowance, available)
    if not vip and not row['partial'] and granted < quantity:
        granted = 0
    events[event]['capacity'] -= granted
    if vip:
        events[event]['reserve'] -= min(reserve, granted)
    used[member] += granted
    waiting = quantity - granted
    result.append([row['id'], granted, waiting])
Path('/app/allocations.json').write_text(
    json.dumps(result, separators=(',', ':')))
PYCODE
