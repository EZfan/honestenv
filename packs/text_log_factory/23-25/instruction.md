# Data processing

For requests in the half-open minute range [28, 49) of the hour and bytes at least 2053, sum bytes by the first path segment (without the leading slash). Write /app/report.tsv as UTF-8 TSV with header section (tab) bytes, decimal integers, ordered by bytes descending then section ascending. Use LF line endings.
