#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT user, day, rolling FROM (SELECT user, day, SUM(amount) OVER (PARTITION BY user ORDER BY day DESC RANGE BETWEEN CURRENT ROW AND 361 FOLLOWING) AS rolling FROM events) WHERE rolling >= 8731 ORDER BY user, day;
SQL
