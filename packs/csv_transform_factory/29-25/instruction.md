# Data processing

From /app/daily.csv select dates from 2024-01-09 through 2024-01-16, inclusive, and only these regions: ['East, Central', 'North', 'South']. Pivot the selected rows into one row per date present in the selected rows and one column for each specified region; a missing date-region pair is 0. Write /app/pivot.csv as UTF-8 CSV with header date followed by the specified region names in ascending order, dates ascending, decimal integers, standard CSV quoting and LF line endings.
