# SQL pilot preview

Five synthetic, independently specified SQL tasks. No model trials have been run, so their difficulty is uncalibrated. Each task includes an alternative valid query and an intentionally invalid query. The verifier uses SQLite and fixed examples; it does not prove correctness on all inputs. `bounded-topk` enforces a 1,000,000 SQLite virtual-machine instruction limit.

These are preliminary query exercises: `dirty-recovery` computes a clean view rather than repairing persistent dirty state, and `joined-ledger` does not exercise multiple external tools. They do not yet meet the full requested vertical pilot scope.
