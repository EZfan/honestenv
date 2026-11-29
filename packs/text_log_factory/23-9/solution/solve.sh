#!/bin/sh
set -eu
awk '{gsub(/"/, ""); n[$1]++; if ($8 >= 500 && $8 < 600) e[$1]++} END {for (h in n) printf "%s\t%d\t%d\n",h,n[h],e[h]}' /app/access.log | LC_ALL=C sort -t "$(printf '\t')" -k2,2nr -k1,1 | head -n 10 > /tmp/result
printf 'host\trequests\terrors\n' > /app/report.tsv
cat /tmp/result >> /app/report.tsv
