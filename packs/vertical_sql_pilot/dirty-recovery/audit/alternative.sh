#!/bin/sh
set -eu
python3 - <<'PY'
import sqlite3
c=sqlite3.connect('/app/ledger.sqlite')
c.execute('BEGIN')
c.execute('CREATE TABLE clean(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL REFERENCES accounts(id), amount INTEGER NOT NULL CHECK(typeof(amount)="integer"))')
c.execute("INSERT OR IGNORE INTO clean SELECT id,account_id,CAST(amount AS INTEGER) FROM ledger WHERE state='committed' AND account_id IN (SELECT id FROM accounts)")
c.execute('DROP TABLE ledger')
c.execute('ALTER TABLE clean RENAME TO ledger')
c.commit()
PY
