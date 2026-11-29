# SQL pipeline repair

Write a single SQLite SELECT statement to `/app/query.sql`. The raw events table has repeated versions and tombstones. Return id and amount of the latest version per id, excluding tombstones. Break equal-version ties by largest sequence, and sort by id.
The verifier supplies tables described below. Do not change the verifier.

```sql
CREATE TABLE events(id INTEGER, version INTEGER, seq INTEGER, amount INTEGER, deleted INTEGER)
```
