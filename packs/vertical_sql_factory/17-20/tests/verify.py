import sqlite3
from pathlib import Path

window, threshold, k, top = 142, 3158, 3, False
fixtures = [
    [(1, 1, threshold), (1, 2, threshold)] + [(u, 1, threshold * (u + 1)) for u in range(2, 6)],
    [(1, 1, 2), (1, 3, threshold), (2, 1, threshold), (2, 4, 1), (3, 2, threshold + 1)],
    [(u, d, (threshold * (u + d) + window) % (threshold + 3)) for u in range(1, 6) for d in (1, 2, window + 2)],
    [(u, 1, 0) for u in range(1, 6)],
]
query = Path('/app/query.sql').read_text()
for rows in fixtures:
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE events(user INTEGER, day INTEGER, amount INTEGER)')
    db.executemany('INSERT INTO events VALUES (?, ?, ?)', rows)
    if top:
        totals = {u: sum(a for x, _, a in rows if x == u) for u, _, _ in rows}
        expected = sorted(((u, v) for u, v in totals.items() if v >= threshold), key=lambda x: (-x[1], x[0]))[:k]
    else:
        expected = []
        for u, d, _ in sorted(rows):
            total = sum(a for x, day, a in rows if x == u and d - window + 1 <= day <= d)
            if total >= threshold:
                expected.append((u, d, total))
    actual = db.execute(query).fetchall()
    db.close()
    assert actual == expected
