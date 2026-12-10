#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT user, day, rolling FROM (SELECT user, day, SUM(amount) OVER (PARTITION BY user ORDER BY day DESC RANGE BETWEEN CURRENT ROW AND 141 FOLLOWING) AS rolling FROM events) WHERE rolling >= 3158 ORDER BY user, day;
SQL
