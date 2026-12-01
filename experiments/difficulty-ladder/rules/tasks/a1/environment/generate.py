import json, random
from pathlib import Path
rng = random.Random(31001)
events = {f'e{i}': {'capacity': 6 + i % 4, 'reserve': 2 + i % 3} for i in range(16)}
rows = []
def add(event, member, tier, window, status, quantity, partial, revision=1, ident=None):
    rows.append(dict(id=len(rows)+1 if ident is None else ident, revision=revision, member=member,
                     tier=tier, window=window, status=status, quantity=quantity, partial=partial, event=event))
for event in events:
    add(event, ' A ', 'vip', 'late', 'open', 3, False)
    add(event, 'a', 'vip', 'early', 'open', 3, False)
    add(event, 'b', 'regular', 'early', 'open', 5, False)
    add(event, 'b', 'regular', 'early', 'open', 3, True)
    add(event, 'c', 'regular', 'late', 'open', 1, True)
    add(event, 'd', 'vip', 'early', 'open', 2, True)
    add(event, 'd', 'vip', 'early', 'cancelled', 2, True, 2, rows[-1]['id'])
    add(event, 'z', 'regular', 'early', 'cancelled', 1, True)
for i in range(25):
    event = f'e{16+i}'
    events[event] = {'capacity': rng.randrange(4, 14), 'reserve': rng.randrange(1,4)}
    for j in range(8):
        add(event, rng.choice(['A',' a ','B','C','D']), rng.choice(['regular','vip']),
            rng.choice(['early','late']), rng.choice(['open','open','cancelled']),
            rng.randrange(1,8), rng.choice([True,False]))
events['reserve-only'] = {'capacity':6,'reserve':4}
add('reserve-only','x','regular','early','open',4,True)
rng.shuffle(rows)
for filename, value in [('requests.json',rows),('events.json',events)]:
    Path('/app',filename).write_text(json.dumps(value,separators=(',',':')))
