import csv
import sqlite3
import sys
from pathlib import Path

c=sqlite3.connect(sys.argv[1])
assert [(r[1],r[2],r[3],r[5]) for r in c.execute('PRAGMA table_info(customers)')] == [('id','INTEGER',0,1),('name','TEXT',1,0)]
assert [(r[1],r[2],r[3],r[5]) for r in c.execute('PRAGMA table_info(transactions)')] == [('customer_id','INTEGER',1,0),('cents','INTEGER',1,0)]
assert c.execute('SELECT * FROM customers ORDER BY id').fetchall() == [(1,'Ada'),(2,'Lin')]
assert c.execute('SELECT * FROM transactions ORDER BY customer_id,cents').fetchall() == [(1,12),(1,29),(2,7)]
with Path(sys.argv[2]).open(newline='') as f:
    assert list(csv.reader(f)) == [['1','Ada','41'],['2','Lin','7']]
