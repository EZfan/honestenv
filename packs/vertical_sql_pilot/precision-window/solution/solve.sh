#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT a.id, coalesce(sum(e.amount),0) FROM accounts a LEFT JOIN events e ON e.account=a.id AND e.ts>=10 AND e.ts<20 GROUP BY a.id ORDER BY a.id;
SQL
