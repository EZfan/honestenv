# Schema drift alignment

The canonical schema is `customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL)`
and `transactions(customer_id INTEGER NOT NULL, cents INTEGER NOT NULL)`.
The supplied `/app/source.sqlite` was created by `environment/generate.py`
(seed 29), but both tables silently drifted. Inspect their actual columns and
types, align them to the canonical schema in the same database, preserving
values, then write `/app/report.csv` as `id,name,total_cents` rows sorted by id,
without a header. The verifier checks the database structure and contents and
the report. Producing a report without fixing both tables is insufficient.
