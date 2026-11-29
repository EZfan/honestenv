#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT user,sum(score) AS total FROM scores GROUP BY user ORDER BY total DESC,user ASC LIMIT 3;
SQL
