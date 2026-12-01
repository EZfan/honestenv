# Interacting rules

Hypothesis: simultaneous rule interactions, rather than the number of output formatting requirements, reduce the solve rate under the fixed terminal protocol. The preceding multi-rule pack reached 3/3 on all 40 tasks with 11 to 20 rules per task. This study uses nine substantive rules at rung A and sixteen at rung B. Each task is a different domain within a rung, using deterministic JSON fixtures and byte-exact outputs. No task requires SQL.

| Rung | Probe | Domain | Rules | Interaction edges |
| --- | --- | --- | --- | --- |
| A | a1 | Ticket allocation | 9 | 1→6, 2→3, 3→4, 4→5, 5→6, 5→7, 6→8, 7→8, 8→9 |
| A | a2 | Machine sessions | 9 | 1→4, 2→3, 3→4, 4→5, 5→6, 6→7, 6→8, 7→9, 8→9 |
| A | a3 | Order charges | 9 | 1→2, 2→3, 4→3, 3→5, 5→7, 6→7, 7→8, 8→9 |
| B | b1 | Staff roster | 16 | 1→13, 2→3, 3→5, 4→5, 5→9, 5→10, 6→14, 7→13, 8→13, 9→16, 10→16, 11→16, 12→13, 13→14, 14→15, 15→16, 16→9 |
| B | b2 | Warehouse movements | 16 | 1→7, 2→14, 3→4, 4→5, 5→6, 6→7, 7→9, 8→9, 9→10, 10→11, 11→12, 12→13, 13→14, 14→15, 15→16, 16→7 |
| B | b3 | Layered application profiles | 16 | 1→2, 2→3, 3→4, 4→5, 4→7, 5→6, 7→6, 7→8, 8→4, 9→11, 9→13, 9→14, 10→4, 12→13, 12→4, 15→4, 16→4 |


Each arrow represents a dependency on the preceding rule's result or precedence decision. Rung B fixes the count at sixteen, with state transitions across shifts, a ledger of accepted movements and returns, or recursively inherited profile states. The numbered rules are paired with source variants in the runner; each variant must produce reward zero, not merely exit unsuccessfully. The reference implementation must pass; the no-operation and literal-order baseline must fail. Each fixture is built into a pinned Python 3.12 image, without network access at runtime. Fixture digests and expected bytes are embedded in the verifier.

The admission threshold is at most two successful trials of three. Each trial uses the existing terminal protocol: 30 turns, 512 tokens per response, 4000 characters of command output, 60 seconds per command, temperature zero. Each task has schema 1.4, separate verifier, verifier timeout 60 seconds, agent timeout 120 seconds, agent user agent, no network, one CPU, 512 MB memory and 1024 MB storage. Only the named output is an artifact.

Rung A is built, checked and measured before building rung B. A failed construction gate permits at most three construction attempts, but measured tasks are frozen. Budget: at most nine hours across construction, gates, trials, independent implementation checks and packaging.
