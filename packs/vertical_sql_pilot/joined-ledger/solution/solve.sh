#!/bin/sh
set -eu
sqlite3 -json /app/ledger.sqlite 'SELECT id,name,cents FROM accounts JOIN entries ON id=account_id ORDER BY id,cents' > /app/export.json
jq '[.[] | {id,name,amount:.cents}]' /app/export.json > /app/transformed.json
python3 - <<'PY'
import json
from collections import defaultdict
rows=json.load(open('/app/transformed.json'))
totals=defaultdict(int)
for row in rows: totals[(row['id'],row['name'])]+=row['amount']
json.dump([dict(id=i,name=n,total=t) for (i,n),t in sorted(totals.items())],open('/app/totals.json','w'))
PY
