#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT o.id, o.qty*(SELECT r.rate FROM rates r WHERE r.product=o.product AND r.day<=o.day ORDER BY r.day DESC LIMIT 1) FROM orders o ORDER BY o.id;
SQL
