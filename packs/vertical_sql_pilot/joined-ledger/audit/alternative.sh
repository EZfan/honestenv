#!/bin/sh
set -eu
sqlite3 -json /app/ledger.sqlite 'SELECT a.id,a.name,e.cents FROM entries e INNER JOIN accounts a ON e.account_id=a.id ORDER BY a.id,e.cents' > /app/export.json
jq 'map(.amount = .cents | del(.cents))' /app/export.json > /app/transformed.json
python3 - <<'PY'
import itertools,json
rows=json.load(open('/app/transformed.json'))
out=[]
for (i,n),group in itertools.groupby(rows,key=lambda r:(r['id'],r['name'])):
    out.append({'id':i,'name':n,'total':sum(r['amount'] for r in group)})
with open('/app/totals.json','w') as f: json.dump(out,f)
PY
