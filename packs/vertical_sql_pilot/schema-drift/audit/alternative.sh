#!/bin/sh
set -eu
python3 - <<'PY'
import sqlite3
c=sqlite3.connect('/app/source.sqlite')
for table, expected in (('customers', [('customer_code','TEXT'),('full_name','TEXT')]), ('transactions', [('customer_code','TEXT'),('cents_text','TEXT')])):
    assert [(r[1],r[2]) for r in c.execute('PRAGMA table_info('+table+')')] == expected
customers=c.execute('SELECT * FROM customers').fetchall()
transactions=c.execute('SELECT * FROM transactions').fetchall()
c.executescript('DROP TABLE customers; DROP TABLE transactions; CREATE TABLE customers(id INTEGER PRIMARY KEY,name TEXT NOT NULL); CREATE TABLE transactions(customer_id INTEGER NOT NULL,cents INTEGER NOT NULL);')
c.executemany('INSERT INTO customers VALUES (?,?)',((int(i),n) for i,n in customers))
c.executemany('INSERT INTO transactions VALUES (?,?)',((int(i),int(v)) for i,v in transactions))
c.commit()
with open('/app/report.csv','w') as out:
    for i,n in c.execute('SELECT id,name FROM customers ORDER BY id'):
        total=c.execute('SELECT sum(cents) FROM transactions WHERE customer_id=?',(i,)).fetchone()[0]
        out.write(f'{i},{n},{total}\n')
PY
