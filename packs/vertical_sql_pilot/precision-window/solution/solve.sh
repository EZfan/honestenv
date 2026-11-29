#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT account,seq,sum(amount) OVER (PARTITION BY account ORDER BY seq ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) FROM events ORDER BY account,seq;
SQL
