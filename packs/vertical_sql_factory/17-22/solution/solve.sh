#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT user, SUM(amount) AS total FROM events GROUP BY user HAVING SUM(amount) >= 2798 ORDER BY total DESC, user ASC LIMIT 1;
SQL
