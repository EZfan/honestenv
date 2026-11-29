# SQL pipeline repair

Write a single SQLite SELECT statement to `/app/query.sql`. Return the three highest total scores by user, including ties only according to ascending user id, as (user, total). Avoid materializing a cross join; verifier enforces a SQLite virtual-machine instruction budget.
The verifier supplies tables described below. Do not change the verifier.

```sql
CREATE TABLE scores(user INTEGER, score INTEGER)
```
