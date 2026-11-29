# Data processing

Join /app/records.csv to /app/prices.csv on id. Include records with quantity at least 9 and sum quantity times price_cents by category. Consider every category in prices.csv, including those with zero qualifying records; output categories whose total is at least 10118122 cents. Write /app/totals.csv as UTF-8 CSV with header category,total_cents, category ascending, decimal integer totals, standard CSV quoting and LF line endings.
