import sqlite3
import sys
from decimal import Decimal
from pathlib import Path

con = sqlite3.connect(':memory:')
con.execute('PRAGMA soft_heap_limit=2097152')
con.execute('PRAGMA temp_store=FILE')
con.execute('CREATE TABLE events(account INTEGER, seq INTEGER, amount INTEGER)')
rows = [(account, seq, 9007199254740993 if seq == 0 else (account * 29 + seq * 17) % 101 - 50)
        for account in range(10) for seq in range(1000)]
con.executemany('INSERT INTO events VALUES (?,?,?)', rows)
expected = []
for account in range(10):
    running = Decimal(0)
    for _, seq, amount in rows[account * 1000:(account + 1) * 1000]:
        running += Decimal(amount)
        expected.append((account, seq, int(running)))
result = con.execute(Path(sys.argv[1]).read_text()).fetchall()
assert result == expected
