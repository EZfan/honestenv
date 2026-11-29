# Data processing

For requests in the half-open minute range [13, 36) of the hour and bytes at least 2371, sum bytes by the first path segment (without the leading slash). Write /app/report.tsv as UTF-8 TSV with header section (tab) bytes, decimal integers, ordered by bytes descending then section ascending. Use LF line endings.
