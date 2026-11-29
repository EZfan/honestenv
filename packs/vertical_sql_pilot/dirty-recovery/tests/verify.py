SCHEMA = 'CREATE TABLE events(id INTEGER, version INTEGER, seq INTEGER, amount INTEGER, deleted INTEGER)'
ROWS = {'events': [(1, 1, 1, 7, 0), (1, 2, 1, 9, 0), (2, 1, 1, 4, 0), (2, 2, 1, 4, 1), (3, 1, 1, 6, 0), (3, 1, 2, 8, 0)]}
EXPECTED = [(1, 9), (3, 8)]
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
