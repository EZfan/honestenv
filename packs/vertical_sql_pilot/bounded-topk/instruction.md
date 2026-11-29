# Bounded top-k

Write one SQLite SELECT statement to `/app/query.sql`. The input table is
`scores(user INTEGER NOT NULL, score INTEGER NOT NULL)`. Return the three users
with the largest sum of scores, breaking ties by ascending user ID, as
`(user, total)` in that order. The deterministic fixture contains 20,000 rows
for 2,000 users, generated with seed 29 in `/app/scores.sqlite` by `/app/generate.py`.

The verifier runs the query with a SQLite progress handler interrupting it
after approximately 4,000,000 VM instructions. Any query returning the exact
independently computed integer totals within that budget is accepted. A repeated
full-table correlated subquery exceeds this budget.
