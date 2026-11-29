SCHEMA = 'CREATE TABLE accounts(id TEXT); CREATE TABLE events(account TEXT, ts INTEGER, amount INTEGER)'
ROWS = {'accounts': [('a',), ('b',)], 'events': [('a', 9, 100), ('a', 10, 9007199254740993), ('a', 19, 2), ('a', 20, 30)]}
EXPECTED = [('a', 9007199254740995), ('b', 0)]
import sqlite3
import sys
from pathlib import Path

db = sqlite3.connect(":memory:")
db.executescript(SCHEMA)
for table, rows in ROWS.items():
    db.executemany("INSERT INTO " + table + " VALUES (" + ",".join("?" for _ in rows[0]) + ")", rows)
steps = [0]
def progress():
    steps[0] += 1
    return int(steps[0] > 1000)
db.set_progress_handler(progress, 1000)
result = db.execute(Path(sys.argv[1]).read_text()).fetchall()
assert result == EXPECTED, (result, EXPECTED)
