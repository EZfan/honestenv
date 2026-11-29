# SQL pipeline repair

Write one SQLite SELECT statement to `/app/query.sql`. The input table is
`scores(user INTEGER NOT NULL, score INTEGER NOT NULL)`. Return the three users
with the largest sum of scores, breaking ties by ascending user ID, as
`(user, total)` in that order. The deterministic fixture contains 20,000 rows
for 2,000 users, generated with seed 29 by `environment/generate.py`.

The verifier runs the query with a SQLite progress handler interrupting it
after approximately 4,000,000 VM instructions. The result must exactly equal
the independently computed integer totals. A repeated full-table correlated
subquery exceeds this budget; use an index or a window-based approach. The verifier checks the query plan or
SQLite bytecode for index use or a window aggregate.
