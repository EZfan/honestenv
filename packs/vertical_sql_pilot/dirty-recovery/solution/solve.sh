#!/bin/sh
set -eu
python3 - <<'PY'
import sqlite3
c=sqlite3.connect('/app/ledger.sqlite')
c.executescript('''
BEGIN;
ALTER TABLE ledger RENAME TO dirty;
CREATE TABLE ledger(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), amount INTEGER NOT NULL CHECK(typeof(amount)='integer'));
INSERT INTO ledger SELECT DISTINCT d.id,d.account_id,CAST(d.amount AS INTEGER) FROM dirty d JOIN accounts a ON a.id=d.account_id WHERE d.state='committed';
DROP TABLE dirty;
COMMIT;
''')
PY
