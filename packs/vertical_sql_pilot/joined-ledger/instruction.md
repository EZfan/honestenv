# SQL pipeline repair

Write a single SQLite SELECT statement to `/app/query.sql`. Join orders to the latest rate valid on the order day (effective day <= order day); return order id and quantity times integer rate, sorted by order id. All orders have a rate.
The verifier supplies tables described below. Do not change the verifier.

```sql
CREATE TABLE orders(id INTEGER, product TEXT, day INTEGER, qty INTEGER); CREATE TABLE rates(product TEXT, day INTEGER, rate INTEGER)
```
