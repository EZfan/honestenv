# Dirty state recovery

Repair `/app/ledger.sqlite` in place. Its deterministic seed-29 fixture is
created by `environment/generate.py`. `accounts(id)` is authoritative. In
`ledger(id, account_id, amount, state)`, retain one copy of each committed
entry whose account exists, remove pending transaction remnants and orphans,
and convert amounts to integers. Rebuild ledger with `id INTEGER PRIMARY KEY`,
`account_id INTEGER NOT NULL REFERENCES accounts(id)`, and `amount INTEGER NOT
NULL CHECK(typeof(amount)='integer')`; remove the state column. Keep the valid
committed entries and their values. Persist the repair; the verifier opens the
file and checks rows, totals, foreign keys, and constraints.
