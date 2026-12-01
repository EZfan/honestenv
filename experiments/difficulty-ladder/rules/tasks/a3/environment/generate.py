import json, random, itertools
from pathlib import Path
rng = random.Random(31003)
rows=[]
for region,customer,channel,plan,fragile,voucher,ret in itertools.product(
    ['north','south'],['member','guest'],['store','web'],['basic','premium'],
    [False,True],['none','fixed','rate'],[False,True]):
    for subtotal in [0,341,699,700,1199,1200,1575,2501]:
        rows.append(dict(id=len(rows)+1,region=region,customer=customer,channel=channel,
                         plan=plan,subtotal=subtotal,fragile=fragile,voucher=voucher,return_=ret))
for r in rows:
    r['return']=r.pop('return_')
rng.shuffle(rows)
Path('/app/orders.json').write_text(json.dumps(rows,separators=(',',':')))
