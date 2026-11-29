import sqlite3
import sys
from pathlib import Path

# Seed 29: deliberately large enough to expose a repeated full-table scan.
rows = [(user, (user * 29 + round_ * 17) % 101)
        for user in range(2000) for round_ in range(10)]
totals = [sum((user * 29 + round_ * 17) % 101 for round_ in range(10))
          for user in range(2000)]
expected = sorted(enumerate(totals), key=lambda row: (-row[1], row[0]))[:3]
db = sqlite3.connect(':memory:')
db.execute('CREATE TABLE scores(user INTEGER NOT NULL, score INTEGER NOT NULL)')
db.executemany('INSERT INTO scores VALUES (?, ?)', rows)
steps = [0]
def progress():
    steps[0] += 1
    return steps[0] > 4000

db.set_progress_handler(progress, 1000)
query = Path(sys.argv[1]).read_text()
result = db.execute(query).fetchall()
assert result == expected, (result, expected)
db.set_progress_handler(None, 0)
opcodes = {row[1].upper() for row in db.execute('EXPLAIN ' + query)}
plan = ' '.join(str(row[3]) for row in db.execute('EXPLAIN QUERY PLAN ' + query)).upper()
assert 'AGGVALUE' in opcodes or 'USING INDEX' in plan or 'USING COVERING INDEX' in plan, 'use a window function or an index'
