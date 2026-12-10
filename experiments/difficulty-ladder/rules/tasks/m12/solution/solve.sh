#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from pathlib import Path
rows = json.loads(Path('/app/signals.json').read_text())
latest = {}
for row in rows:
    row['machine'] = row['machine'].strip().lower()
    ident = row['id']
    if ident not in latest or row['revision'] > latest[ident]['revision']:
        latest[ident] = row
order = {'stop':0, 'start':1, 'pulse':2}
signals = [r for r in latest.values() if r['quality']=='good' or r['kind']=='stop']
signals.sort(key=lambda r:(r['machine'],r['minute'],order[r['kind']],r['id']))
opened = {}
result = []
def close(machine, end):
    start, mode, deadline = opened.pop(machine)
    if end - start >= 2 or mode == 'test':
        result.append([machine,start,end,mode])
for row in signals:
    machine = row['machine']
    minute = row['minute']
    kind = row['kind']
    if machine in opened and opened[machine][2] < minute:
        close(machine, opened[machine][2])
    if kind == 'start':
        if machine in opened:
            close(machine,minute)
        mode = row['mode']
        deadline = minute + (12 if mode == 'normal' else 6)
        opened[machine] = (minute,mode,deadline)
    elif machine in opened:
        start, mode, deadline = opened[machine]
        if kind == 'pulse' and mode == 'normal' and row['quality']=='good':
            opened[machine] = (start,mode,max(deadline,minute+4))
        elif kind == 'stop':
            close(machine,minute)
for machine in list(opened):
    close(machine,opened[machine][2])
result = [r for r in result if r[3] != 'normal' or r[2] - r[1] >= 4]
for row in result:
    if row[3] == 'test':
        row[2] = min(row[2], row[1] + 4)
merged = []
for row in sorted(result):
    if merged and merged[-1][0] == row[0] and merged[-1][3] == row[3] and row[1] <= merged[-1][2] + 2:
        merged[-1][2] = max(merged[-1][2], row[2])
    else:
        merged.append(row)
result = merged
result.sort()
Path('/app/sessions.json').write_text(
    json.dumps(result,separators=(',',':')))
PYCODE
