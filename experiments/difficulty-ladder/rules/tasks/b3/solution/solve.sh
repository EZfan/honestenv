#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from pathlib import Path

def load(name):
    return json.loads(Path('/app',name).read_text())

defaults = load('defaults.json')
aliases = load('aliases.json')
latest = {}
for r in load('profiles.json'):
    r['name'] = r['name'].strip().lower()
    r['parent'] = r['parent'].strip().lower()
    name = r['name']
    if name not in latest or r['revision'] > latest[name]['revision']:
        latest[name] = r
active = {name:r for name,r in latest.items() if r['enabled']}
resolved = {}

def resolve(name):
    if name in resolved:
        return resolved[name]
    r = active[name]
    parent = r['parent']
    if parent in active:
        previous = resolve(parent)
        cfg = previous['settings'].copy()
        locks = set(previous['locks'])
    else:
        cfg = defaults.copy()
        locks = set()

    overrides = {}
    for key in sorted(r['settings']):
        if key in aliases:
            overrides[aliases[key]] = r['settings'][key]
    for key,value in r['settings'].items():
        if key in defaults:
            overrides[key] = value
    special = r['owner'] and r['emergency']
    for key,value in overrides.items():
        if key in locks and not (special and key != 'mode'):
            continue
        cfg[key] = defaults[key] if value is None else value
    locks.update(r['locks'])

    batch = cfg['mode'] == 'batch'
    workers_max = 8 if batch else (6 if special else 4)
    cfg['workers'] = min(workers_max,max(1,cfg['workers']))
    workers = cfg['workers']

    retry_max = 5 if batch else 2
    retry_min = 1 if cfg['audit'] else 0
    cfg['retries'] = min(retry_max,max(retry_min,cfg['retries']))

    remote = cfg['storage'] == 'remote'
    cfg['timeout'] = min(120,max(10,cfg['timeout'],5*workers))
    if remote:
        cfg['timeout'] = max(cfg['timeout'],40)

    binary = cfg['format'] == 'binary'
    audit = cfg['audit']
    if (remote and not (special and batch)) or (audit and binary):
        cfg['cache'] = False
    if cfg['cache']:
        cfg['cache_mb'] = min(16*workers,max(8,cfg['cache_mb']))
    else:
        cfg['cache_mb'] = 0

    if batch:
        cfg['batch_size'] = min(200,max(20 if workers>4 else 1,cfg['batch_size']))
    else:
        cfg['batch_size'] = 1

    if binary and not (remote and not audit):
        cfg['compress'] = False
    if cfg['compress'] or audit:
        cfg['checksum'] = True

    if audit:
        cfg['trace'] = batch or not remote
    entry = {'settings':dict(sorted(cfg.items())),'locks':sorted(locks)}
    resolved[name] = entry
    return entry

result = {name:resolve(name) for name in sorted(active)}
Path('/app/profiles-effective.json').write_text(
    json.dumps(result,separators=(',',':')))
PYCODE
