import sqlite3
import sys

c = sqlite3.connect(sys.argv[1])
c.execute('PRAGMA foreign_keys=ON')
assert c.execute('PRAGMA integrity_check').fetchone() == ('ok',)
assert c.execute('PRAGMA foreign_key_check').fetchall() == []
assert [(x[1], x[2], x[3], x[5]) for x in c.execute('PRAGMA table_info(ledger)')] == [
    ('id', 'INTEGER', 0, 1), ('account_id', 'INTEGER', 1, 0), ('amount', 'INTEGER', 1, 0)]
assert c.execute('SELECT * FROM ledger ORDER BY id').fetchall() == [(1, 1, 29), (2, 2, 12)]
assert c.execute('SELECT sum(amount) FROM ledger').fetchone() == (41,)
assert c.execute('PRAGMA foreign_key_list(ledger)').fetchone()[2:5] == ('accounts', 'account_id', 'id')
for sql in ("INSERT INTO ledger VALUES (1,1,1)", "INSERT INTO ledger VALUES (3,999,1)", "INSERT INTO ledger VALUES (3,1,'bad')"):
    try:
        c.execute(sql)
    except sqlite3.IntegrityError:
        pass
    else:
        raise AssertionError('constraint missing: ' + sql)
