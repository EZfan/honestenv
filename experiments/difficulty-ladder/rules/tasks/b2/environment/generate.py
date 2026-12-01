import json,random
from pathlib import Path
rng=random.Random(32002)
warehouses=['east','west','south']
skus=['a','b','c']
stock=[dict(warehouse=w,sku=s,quantity=8,capacity=20,reserve=4)
       for w in warehouses for s in skus]
aliases={'alpha':'a','beta':'b','gamma':'c'}
rows=[]
def add(day,wh,sku,kind,qty,customer='c0',premium=False,urgent=False,
        void=False,damaged=False,destination='',reference=0,revision=1,ident=None):
    rows.append(dict(id=len(rows)+1 if ident is None else ident,revision=revision,
        day=day,warehouse=wh,sku=sku,kind=kind,quantity=qty,customer=customer,
        premium=premium,urgent=urgent,void=void,damaged=damaged,
        destination=destination,reference=reference))
    return rows[-1]['id']
for day in range(35):
    for w in warehouses:
        for sku in skus:
            alias=next(k for k,v in aliases.items() if v==sku)
            add(day,' '+w.upper()+' ',alias,'receipt',rng.randrange(1,14),
                urgent=rng.choice([True,False]),damaged=rng.choice([True,False]))
            sale=add(day,w,sku,'sale',rng.randrange(1,13),customer='c0',
                premium=rng.choice([True,False]),urgent=rng.choice([True,False]))
            add(day,w,alias,'sale',rng.randrange(1,9),customer='c0',
                premium=rng.choice([True,False]),urgent=True)
            add(day+1,w,sku,'return',5,reference=sale,damaged=rng.choice([True,False]))
            add(day+2,w,alias,'return',7,reference=sale,damaged=rng.choice([True,False]))
            add(day+9,w,sku,'return',3,reference=sale)
            add(day+1,w,sku,'return',3,reference=sale,customer='other')
            add(day,w,sku,'transfer',rng.randrange(1,12),urgent=rng.choice([True,False]),
                destination=rng.choice(warehouses))
            ident=add(day,w,sku,'correction',rng.randrange(-8,10),
                urgent=rng.choice([True,False]),void=rng.choice([True,False]))
            if day%3==0:
                add(day,w,sku,'correction',rng.randrange(-12,15),urgent=True,
                    void=True,revision=2,ident=ident)
rng.shuffle(rows)
for filename,value in [('stock.json',stock),('aliases.json',aliases),('movements.json',rows)]:
    Path('/app',filename).write_text(json.dumps(value,separators=(',',':')))
