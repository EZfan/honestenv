"""Create deterministic seed-29 ledger fixture."""
import sqlite3
import sys
from pathlib import Path
p=Path(sys.argv[1]); p.unlink(missing_ok=True)
c=sqlite3.connect(p)
c.executescript('''CREATE TABLE accounts(id INTEGER PRIMARY KEY,name TEXT);
CREATE TABLE entries(account_id INTEGER,cents INTEGER);
INSERT INTO accounts VALUES (1,'Ada'),(2,'Lin');
INSERT INTO entries VALUES (1,29),(1,12),(2,7);''')
c.commit()
