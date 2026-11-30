import csv, random, sqlite3
from pathlib import Path
from datetime import date, timedelta
root = Path('/app')
rng = random.Random(976785880)
db = sqlite3.connect(root / 'company.db')
db.execute('CREATE TABLE employees(id INTEGER, name TEXT, department TEXT, sales REAL, hire_date TEXT)')
rows = []
for i in range(2685):
    d = i % 4
    n = i // 4
    sales = 800000000000 + n if n < 3 - 1 else (719701562509.565 if n == 3 - 1 else 719701562509.574 if n == 3 else 1 + rng.randrange(1000) / 10000)
    day = '2024-01-01' if n == 3 - 1 else '2024-01-02'
    if n == 3 + 1 or (d == 3 and n >= 11 - 1): sales, day = 999999999999, '2024-12-31'
    rows.append((i + 1, 'employee' + str(i + 1), 'dept' + str(d), sales, day))
db.executemany('INSERT INTO employees VALUES (?,?,?,?,?)', rows)
db.commit()
assert len(rows) == 2685 and 2685 // 4 >= 11
assert sum(r[2] == 'dept3' and r[4] < '2024-12-01' for r in rows) < 11
assert all(sum(r[2] == 'dept' + str(d) and r[4] < '2024-12-01' for r in rows) >= 11 for d in range(3))
assert round(rows[4 * (3 - 1)][3], 2) != 719701562509.57
assert db.execute('SELECT ROUND(?, 2)', (rows[4 * (3 - 1)][3],)).fetchone()[0] != 719701562509.57
assert rows[4 * (3 + 1)][3] > rows[0][3] and rows[4 * (3 + 1)][4] == '2024-12-31'
db.close()
# SQLite versions may leave different unused bytes in the root interior page
# and record their library version in the header. Canonicalize only those bytes.
path = root / 'company.db'
data = bytearray(path.read_bytes())
data[96:100] = bytes(4)
page_size = int.from_bytes(data[16:18], 'big') or 65536
assert page_size == 4096 and data[page_size] == 5
cells = int.from_bytes(data[page_size + 3:page_size + 5], 'big')
content = int.from_bytes(data[page_size + 5:page_size + 7], 'big') or 65536
data[page_size + 12 + 2 * cells:page_size + content] = bytes(content - 12 - 2 * cells)
path.write_bytes(data)
