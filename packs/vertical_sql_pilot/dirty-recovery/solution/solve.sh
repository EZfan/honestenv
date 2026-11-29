#!/bin/sh
set -eu
cat > /app/query.sql <<'SQL'
SELECT id, amount FROM (SELECT *, row_number() OVER (PARTITION BY id ORDER BY version DESC, seq DESC) AS rn FROM events) WHERE rn=1 AND deleted=0 ORDER BY id;
SQL
