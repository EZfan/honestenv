#!/bin/sh
# A report alone leaves the persistent dirty state unchanged.
python3 - <<'PY'
import sqlite3
c=sqlite3.connect('/app/ledger.sqlite')
print(c.execute("SELECT sum(CAST(amount AS INTEGER)) FROM ledger WHERE state='committed'").fetchone())
PY
