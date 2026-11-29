SELECT a.id, coalesce((SELECT sum(amount) FROM events e WHERE e.account=a.id AND e.ts BETWEEN 10 AND 19),0) FROM accounts a ORDER BY a.id;
