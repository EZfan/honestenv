#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from pathlib import Path
rows=json.loads(Path('/app/signals.json').read_text())
latest={}
for r in rows:
    r['machine']=r['machine'].strip().lower()
    if r['id'] not in latest or r['revision']>latest[r['id']]['revision']: latest[r['id']]=r
active={}
out=[]
for r in sorted(latest.values(),key=lambda r:(r['machine'],r['minute'],r['id'])):
    if r['quality']=='bad': continue
    m,t,k=r['machine'],r['minute'],r['kind']
    if k=='start': active[m]=(t,r['mode'],t+12)
    elif k=='pulse' and m in active:
        s,mode,d=active[m];active[m]=(s,mode,max(d,t+4))
    elif k=='stop' and m in active:
        s,mode,d=active.pop(m)
        if min(d,t)-s>=2: out.append([m,s,min(d,t),mode])
for m,(s,mode,d) in active.items(): out.append([m,s,d,mode])
Path('/app/sessions.json').write_text(json.dumps(sorted(out),separators=(',',':')))
PYCODE
