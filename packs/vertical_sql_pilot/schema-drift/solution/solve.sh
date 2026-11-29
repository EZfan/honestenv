#!/bin/sh
set -eu
python3 - <<'PY'
import csv, sqlite3
c=sqlite3.connect('/app/source.sqlite')
assert [r[1] for r in c.execute('PRAGMA table_info(customers)')] == ['customer_code','full_name']
assert [r[1] for r in c.execute('PRAGMA table_info(transactions)')] == ['customer_code','cents_text']
c.executescript('''
BEGIN;
ALTER TABLE customers RENAME TO old_customers;
ALTER TABLE transactions RENAME TO old_transactions;
CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE transactions(customer_id INTEGER NOT NULL, cents INTEGER NOT NULL);
INSERT INTO customers SELECT CAST(customer_code AS INTEGER),full_name FROM old_customers;
INSERT INTO transactions SELECT CAST(customer_code AS INTEGER),CAST(cents_text AS INTEGER) FROM old_transactions;
DROP TABLE old_customers;
DROP TABLE old_transactions;
COMMIT;
''')
with open('/app/report.csv','w',newline='') as f:
    csv.writer(f,lineterminator='\n').writerows(c.execute('SELECT id,name,sum(cents) FROM customers JOIN transactions ON id=customer_id GROUP BY id,name ORDER BY id'))
PY
