#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
WITH totals AS (SELECT user,sum(score) AS total FROM scores GROUP BY user),
ranked AS (SELECT user,total,row_number() OVER (ORDER BY total DESC,user) AS rn FROM totals)
SELECT user,total FROM ranked WHERE rn<=3 ORDER BY rn;
SQL
