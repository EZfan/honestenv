# Precision window

Write a single SQLite SELECT to `/app/query.sql`. Input is
`events(account INTEGER, seq INTEGER, amount INTEGER)`, with unique `(account,
seq)` and integer amounts. Return `(account, seq, cumulative_amount)` for every
row in account and sequence order. The running sum includes the current row and
resets for each account. The 10,000-row fixture is generated deterministically
with seed 29 in `/app/events.sqlite` by `/app/generate.py`; amounts exceed binary64's exact range.

The verifier sets `PRAGMA soft_heap_limit=2097152` and uses file-backed temporary
storage. This is a declarative advisory setting; the verifier does not establish
a memory bound.
Every result must equal an independently computed decimal integer exactly
(tolerance zero); floating-point sums are invalid.
