WITH totals AS (SELECT user,sum(score) AS total FROM scores GROUP BY user) SELECT user,total FROM totals ORDER BY total DESC,user LIMIT 3;
