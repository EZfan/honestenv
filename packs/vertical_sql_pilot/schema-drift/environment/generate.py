"""Create the drifted seed-29 fixture."""
import sqlite3
import sys
from pathlib import Path
p = Path(sys.argv[1]); p.unlink(missing_ok=True)
c = sqlite3.connect(p)
c.executescript('''
CREATE TABLE customers(customer_code TEXT, full_name TEXT);
CREATE TABLE transactions(customer_code TEXT, cents_text TEXT);
INSERT INTO customers VALUES ('1','Ada'),('2','Lin');
INSERT INTO transactions VALUES ('1','29'),('1','12'),('2','7');
''')
c.commit()
