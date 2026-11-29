WITH ranked AS (
  SELECT user, sum(score) OVER (PARTITION BY user) AS total,
         row_number() OVER (PARTITION BY user ORDER BY score) AS rn
  FROM scores
)
SELECT user,total FROM ranked WHERE rn=1 ORDER BY total DESC,user LIMIT 3;
