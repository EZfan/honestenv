SCHEMA = 'CREATE TABLE orders(id INTEGER, product TEXT, day INTEGER, qty INTEGER); CREATE TABLE rates(product TEXT, day INTEGER, rate INTEGER)'
ROWS = {'orders': [(1, 'x', 2, 3), (2, 'x', 5, 2), (3, 'y', 1, 4)], 'rates': [('x', 1, 7), ('x', 5, 9), ('y', 1, 3)]}
EXPECTED = [(1, 21), (2, 18), (3, 12)]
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
