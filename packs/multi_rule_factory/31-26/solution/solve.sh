#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from math import ceil
groups = {}
with open('/app/latency.log') as f:
    for line in f:
        r = dict(part.split('=', 1) for part in line.split())
        if r['status'] != 'client_error': groups.setdefault(r['service'], []).append(int(r['ms']))
result = {s: sorted(v)[ceil(95*len(v)/100)-1] for s, v in groups.items() if len(v) >= 18}
with open('/app/p95.json', 'w') as f: json.dump(result, f, sort_keys=True, separators=(',', ':'))
PYCODE
