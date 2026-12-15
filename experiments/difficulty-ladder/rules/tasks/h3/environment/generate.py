import json, random
from pathlib import Path
rng = random.Random(31002)
rows = []
def add(machine, minute, kind, mode='normal', quality='good', revision=1, ident=None):
    rows.append(dict(id=len(rows)+1 if ident is None else ident,revision=revision,
                     machine=machine,minute=minute,kind=kind,mode=mode,quality=quality))
for i in range(12):
    m=f'm{i}'
    add(' '+m.upper()+' ',0,'start')
    add(m,10,'pulse')
    add(m,14,'stop',quality='bad')
    add(m,20,'start')
    add(m,21,'start','test')
    add(m,22,'stop')
    add(m,30,'start')
    add(m,31,'start','test',quality='bad')
    add(m,44,'stop')
    add(m,50,'start')
    add(m,50,'stop')
    add(m,53,'start','test')
    add(m,55,'pulse')
    add(m,57,'pulse')
    add(m,70,'start',revision=1)
    add(m,80,'start',revision=2,ident=rows[-1]['id'])
for i in range(20):
    for j in range(20):
        add(f'r{i}',rng.randrange(100),rng.choice(['start','pulse','stop']),
            rng.choice(['normal','test']),rng.choice(['good','good','bad']))
rng.shuffle(rows)
Path('/app/signals.json').write_text(json.dumps(rows,separators=(',',':')))
