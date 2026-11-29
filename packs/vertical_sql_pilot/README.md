# SQL vertical pilot

Five synthetic tasks with deterministic seed-29 fixtures. They exercise
persistent recovery, sqlite3/jq/Python pipeline artifacts, schema alignment,
SQLite VM instruction limits, and exact integer window aggregation versus
floating-point summation. Each task records a reference solution, a distinct
alternative, a semantic counterexample, and replay commands. Fixed fixtures and
artifact checks do not prove correctness for arbitrary inputs or prove which
executable produced an artifact. The precision verifier sets an advisory SQLite
soft heap limit only as a declarative setting; it does not verify a memory bound. No model trials have been run, so difficulty is not
calibrated.
