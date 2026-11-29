# SQL pipeline repair

Write a single SQLite SELECT statement to `/app/query.sql`. For each account sum integer amounts with timestamps in the half-open interval [10,20). Return account and integer total, including accounts with no matching rows as zero, sorted by account. Amounts exceed floating point exact precision.
The verifier supplies tables described below. Do not change the verifier.

```sql
CREATE TABLE accounts(id TEXT); CREATE TABLE events(account TEXT, ts INTEGER, amount INTEGER)
```
