import json, random
from pathlib import Path
rng=random.Random(32001)
workers=[]
sites=['east','west','south']
skills=['cook','pack','drive']
for i in range(28):
    workers.append(dict(id=f' W{i:02d} ' if i%3==0 else f'w{i:02d}',
        home=rng.choice(sites),primary=[rng.choice(skills)],
        cross=[rng.choice(skills)],travel=rng.choice([False,True]),
        senior=rng.choice([False,True]),trainee=rng.choice([False,False,True]),
        part_time=rng.choice([False,True]),unavailable=rng.sample(range(21),3),
        blackout=rng.sample(range(21),2),daily_limit=rng.choice([120,180,240,300]),
        weekly_limit=rng.choice([300,420,540,720])))
shifts=[]
for day in range(21):
    for j in range(15):
        start=rng.choice([0,30,60,90,120,150,180,210,240,300,360])
        shifts.append(dict(id=len(shifts)+1,revision=1,day=day,start=start,
            end=start+rng.choice([60,90,120,150,210]),site=rng.choice(sites),
            skill=rng.choice(skills),emergency=rng.choice([False,True]),
            cancelled=rng.choice([False,False,False,True]),priority=rng.randrange(4),
            demand=rng.randrange(1,5)))
        if j==0:
            newer=shifts[-1].copy()
            newer.update(revision=2, cancelled=not newer['cancelled'], priority=9)
            shifts.append(newer)
rng.shuffle(shifts)
rng.shuffle(workers)
for filename,value in [('workers.json',workers),('shifts.json',shifts)]:
    Path('/app',filename).write_text(json.dumps(value,separators=(',',':')))
