# SQL pipeline repair

Write a single SQLite SELECT statement to `/app/query.sql`. Events contain JSON records from two schema versions: use integer cents in cents, or the legacy integer amount when cents is absent. Sum per account and sort by account.
The verifier supplies tables described below. Do not change the verifier.

```sql
CREATE TABLE events(account TEXT, payload TEXT)
```
