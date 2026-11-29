# Data processing

Count requests and 5xx statuses for each host in /app/access.log. Write /app/report.tsv as UTF-8 TSV with header host (tab) requests (tab) errors, decimal integers, sorted by requests descending then host ascending, and keep the first 15 data rows. Use LF line endings.
