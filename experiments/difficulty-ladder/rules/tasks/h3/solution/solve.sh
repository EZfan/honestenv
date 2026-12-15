#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from collections import deque
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path


@dataclass
class Session:
    start: int
    mode: str
    deadline: int


rows = json.loads(Path('/app/signals.json').read_text())
latest = {}
for row in rows:
    row['machine'] = row['machine'].strip().lower()
    signal_id = row['id']
    if signal_id not in latest or row['revision'] > latest[signal_id]['revision']:
        latest[signal_id] = row

order = {'stop': 0, 'start': 1, 'pulse': 2}
signals = [row for row in latest.values() if row['quality'] == 'good' or row['kind'] == 'stop']
signals.sort(key=lambda row: (row['machine'], row['minute'], order[row['kind']], row['id']))

closed = []
for machine, group in groupby(signals, key=lambda row: row['machine']):
    active = interrupted = None
    pending = deque(group)
    while pending or active:
        signal = pending.popleft() if pending else None
        if interrupted and (signal is None or signal['kind'] == 'start'
                            or active.deadline < signal['minute']):
            closed.pop()
            active, interrupted = interrupted, None
        if signal is None:
            closed.append((machine, active, active.deadline))
            break

        minute = signal['minute']
        kind = signal['kind']
        mode = signal['mode']
        if active and active.deadline < minute:
            closed.append((machine, active, active.deadline))
            active = interrupted = None

        if (kind == 'pulse' and mode == 'test' and active and active.mode == 'normal'
                and pending and pending[0]['kind'] == 'start' and pending[0]['mode'] == 'test'
                and pending[0]['minute'] <= minute + 6):
            pending.popleft()
            kind = 'start'

        if kind == 'start':
            interrupted = None
            if active:
                closed.append((machine, active, minute))
                if active.mode == 'normal' and mode == 'test':
                    interrupted = active
            active = Session(minute, mode, minute + (12 if mode == 'normal' else 6))
        elif active and kind == 'stop':
            closed.append((machine, active, minute))
            active = interrupted = None
        elif active and kind == 'pulse':
            if interrupted and mode == 'normal' and minute <= interrupted.deadline:
                closed.pop()
                active, interrupted = interrupted, None
            if active.mode == 'normal':
                active.deadline = max(active.deadline, minute + 4)

reported = []
for machine, session, end in closed:
    if session.mode == 'normal' and end - session.start < 4:
        continue
    if session.mode == 'test':
        end = min(end, session.start + 4)
    reported.append([machine, session.start, end, session.mode])

merged = []
for row in sorted(reported):
    if (merged and merged[-1][0] == row[0] and merged[-1][3] == row[3]
            and row[1] <= merged[-1][2] + 2):
        merged[-1][2] = max(merged[-1][2], row[2])
    else:
        merged.append(row)
Path('/app/sessions.json').write_text(json.dumps(sorted(merged), separators=(',', ':')))
PYCODE
