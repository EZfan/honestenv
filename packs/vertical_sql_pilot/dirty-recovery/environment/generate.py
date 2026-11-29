"""Create the reproducible dirty database (seed 29)."""
import sqlite3
import sys
from pathlib import Path

path = Path(sys.argv[1])
path.unlink(missing_ok=True)
c = sqlite3.connect(path)
c.executescript('''
CREATE TABLE accounts(id INTEGER PRIMARY KEY);
INSERT INTO accounts VALUES (1),(2);
CREATE TABLE ledger(id, account_id, amount, state);
INSERT INTO ledger VALUES (1,1,'29','committed'),(1,1,'29','committed'),
 (2,2,'12','committed'),(3,999,'7','committed'),(4,1,'100','pending');
''')
c.commit()
