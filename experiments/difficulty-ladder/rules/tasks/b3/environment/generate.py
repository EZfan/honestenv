import json, random
from pathlib import Path
rng=random.Random(32003)
defaults=dict(mode='batch',workers=2,retries=2,timeout=30,cache=True,
    cache_mb=32,batch_size=10,format='json',storage='local',
    compress=False,checksum=False,audit=False,trace=False)
aliases=dict(threads='workers',pool='workers',wait='timeout',memo='cache',
    size='cache_mb',chunk='batch_size',outfmt='format',backend='storage',
    zip='compress',check='checksum',log='audit',debug='trace')
rows=[]
keys=list(defaults)
choices={'mode':['batch','stream'],'format':['json','binary'],'storage':['local','remote']}
def value(key):
    if rng.random()<0.12: return None
    d=defaults[key]
    if key in choices:return rng.choice(choices[key])
    if type(d)==bool:return rng.choice([True,False])
    return rng.choice([-5,0,1,3,7,10,18,33,80,150,250])
for i in range(360):
    name=f'p{i:03d}'
    parent='' if i==0 or i%9==0 else f' P{rng.randrange(i):03d} '
    settings={}
    for key in rng.sample(keys,rng.randrange(3,11)):
        spellings=[a for a,v in aliases.items() if v==key]
        k=rng.choice([key]+spellings)
        settings[k]=value(key)
        if spellings and rng.random()<0.3:
            settings[key]=value(key)
            settings[spellings[0]]=value(key)
    rows.append(dict(name=(' '+name.upper()+' ') if i%2 else name,revision=1,
        parent=parent,enabled=rng.choice([True,True,True,False]),
        owner=rng.choice([True,False]),emergency=rng.choice([True,False]),
        settings=settings,locks=rng.sample(keys,rng.randrange(4))))
    if i%5==0:
        changed=rows[-1].copy();changed.update(name=name,revision=2,
            settings={**settings,'workers':9},enabled=True)
        rows.append(changed)
rng.shuffle(rows)
for filename,value in [('defaults.json',defaults),('aliases.json',aliases),('profiles.json',rows)]:
    Path('/app',filename).write_text(json.dumps(value,separators=(',',':')))
