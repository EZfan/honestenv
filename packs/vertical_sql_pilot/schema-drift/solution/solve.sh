#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT account, sum(coalesce(json_extract(payload,'$.cents'), json_extract(payload,'$.amount'))) FROM events GROUP BY account ORDER BY account;
SQL
