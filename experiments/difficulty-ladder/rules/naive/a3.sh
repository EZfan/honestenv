#!/bin/sh
set -eu
python - <<'PYCODE'
import json
from pathlib import Path
out={}
for r in sorted(json.loads(Path('/app/orders.json').read_text()),key=lambda r:r['id']):
    s=r['subtotal'];a=s
    if r['plan']=='premium': a-=a//10
    if r['customer']=='member' and r['channel']=='web': a=max(0,a-150)
    if s>=700:
        a=max(0,a-(250 if r['voucher']=='fixed' else a//5 if r['voucher']=='rate' else 0))
    ship=300 if r['region']=='north' else 450
    if a>=1200 or r['channel']=='store': ship=0
    fee=180 if r['fragile'] else 0
    total=a+ship+fee;total+=(total*(5 if r['region']=='north' else 9)+50)//100
    if r['return']: total=-total
    if r['customer']=='member' and r['channel']=='web':total=min(total,s+100)
    out[str(r['id'])]=total
Path('/app/charges.json').write_text(json.dumps(out,separators=(',',':')))
PYCODE
