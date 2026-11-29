# Data processing

For requests in the half-open minute range [23, 41) of the hour and bytes at least 1555, sum bytes by the first path segment (without the leading slash). Write /app/report.tsv as UTF-8 TSV with header section (tab) bytes, decimal integers, ordered by bytes descending then section ascending. Use LF line endings.
