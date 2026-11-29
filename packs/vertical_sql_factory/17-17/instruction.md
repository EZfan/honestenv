# SQL aggregation

Write a SQLite SELECT statement to /app/query.sql. The table events(user INTEGER, day INTEGER, amount INTEGER) has unique (user, day) rows. Return (user, day, rolling) for each row, where rolling is the sum for that user over the current and preceding 122 days; retain rows whose rolling sum is at least 1919, ordered by user then day.
