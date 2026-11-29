#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT user, day, rolling FROM (SELECT user, day, SUM(amount) OVER (PARTITION BY user ORDER BY day RANGE BETWEEN 235 PRECEDING AND CURRENT ROW) AS rolling FROM events) WHERE rolling >= 3583 ORDER BY user, day;
SQL
