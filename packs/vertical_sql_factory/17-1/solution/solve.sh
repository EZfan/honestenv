#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT user, SUM(amount) AS total FROM events GROUP BY user HAVING SUM(amount) >= 8851 ORDER BY total DESC, user ASC LIMIT 3;
SQL
