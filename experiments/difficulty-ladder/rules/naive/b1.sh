#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from pathlib import Path
from collections import defaultdict

workers = json.loads(Path('/app/workers.json').read_text())
shifts = json.loads(Path('/app/shifts.json').read_text())
for worker in workers:
    worker['id'] = worker['id'].strip().lower()
latest = {}
for shift in shifts:
    ident = shift['id']
    if ident not in latest or shift['revision'] > latest[ident]['revision']:
        latest[ident] = shift

active = []
for shift in latest.values():
    if shift['cancelled']:
        continue
    if shift['end'] - shift['start'] > 180:
        continue
    active.append(shift)
active.sort(key=lambda s: (s['day'],s['start'],s['id']))
daily = defaultdict(int)
weekly = defaultdict(int)
history = defaultdict(list)
result = []

for shift in active:
    day = shift['day']
    week = day // 7
    start, end = shift['start'], shift['end']
    duration = end - start
    site, skill = shift['site'], shift['skill']
    urgent = shift['emergency']
    eligible = []
    for w in workers:
        ident = w['id']
        if skill not in w['primary']:
            continue
        if w['home'] != site and not w['travel']:
            continue
        if day in w['blackout'] or (day in w['unavailable']):
            continue
        previous = history[ident,day]
        if any(a < end and start < b for a,b,_ in previous):
            continue
        if any(
                b <= start and start-b < 30 and other != site for a,b,other in previous):
            continue
        daily_limit = w['daily_limit']
        if False:
            daily_limit += 60
        if daily[ident,day] + duration > daily_limit:
            continue
        weekly_limit = w['weekly_limit']
        if False:
            weekly_limit += 45
        if weekly[ident,week] + duration > weekly_limit:
            continue
        eligible.append(w)

    eligible.sort(key=lambda w: (w['id'],))
    selected = []
    while len(selected) < shift['demand']:
        mentor = any(w['senior'] and not w['trainee'] for w in selected)
        candidates = [w for w in eligible if not w['trainee'] or mentor]
        if not candidates:
            break
        chosen = candidates[0]
        selected.append(chosen)
        eligible.remove(chosen)

    if len(selected) < shift['demand']:
        selected = []
    for w in selected:
        ident = w['id']
        daily[ident,day] += duration
        weekly[ident,week] += duration
        history[ident,day].append((start,end,site))
    assigned = [w['id'] for w in selected]
    result.append([shift['id'],assigned,shift['demand']-len(assigned)])

Path('/app/roster.json').write_text(
    json.dumps(result,separators=(',',':')))
PYCODE
