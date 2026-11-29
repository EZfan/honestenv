# SQL vertical pilot

Five synthetic tasks with deterministic seed-29 fixtures. They exercise
persistent recovery, sqlite3/jq/Python pipeline artifacts, schema alignment,
SQLite VM instruction limits, and integer window aggregation under SQLite's
advisory soft heap limit. Each task records a reference solution, a distinct
alternative, a semantic counterexample, and replay commands. Fixed fixtures and
artifact checks do not prove correctness for arbitrary inputs or prove which
executable produced an artifact. SQLite's soft limit is advisory, not a hard
process memory limit. No model trials have been run, so difficulty is not
calibrated.
