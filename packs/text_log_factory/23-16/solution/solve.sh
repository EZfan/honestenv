#!/bin/sh
set -eu
awk '{gsub(/"/, ""); split($4,t,":"); split($7,a,"/"); if (t[3] >= 20 && t[3] < 34 && $9 >= 3322) sum[a[2]] += $9} END {for (s in sum) printf "%s\t%d\n",s,sum[s]}' /app/access.log | LC_ALL=C sort -t "$(printf '\t')" -k2,2nr -k1,1 > /tmp/result
printf 'section\tbytes\n' > /app/report.tsv
cat /tmp/result >> /app/report.tsv
