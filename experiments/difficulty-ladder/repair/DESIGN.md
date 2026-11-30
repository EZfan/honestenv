# Repair ladder design

## Hypothesis

Repair requires identifying deviations in an already runnable program before the output can be produced. With a 4,000-character command-output window, longer source and more interacting deviations may consume more of the 30-turn budget.

Rung A targets approximately 150 source lines and six independently decisive deviations, with at most 40 changed source lines. Rung B targets approximately 250 source lines and ten deviations, including a quadratic algorithm that exceeds the 60-second command limit on the fixture and at least two interacting deviations. The corrected program must run in under five seconds.

| Rung | Probe | Domain | Planned variation |
| --- | --- | --- | --- |
| A | a1 | Billing | Integer rounding, status filtering, quantity limit, discount cap, free-shipping boundary, duplicate IDs |
| A | a2 | Inventory | Unit conversion, sequence ties, event deduplication, lot ordering, shortage accumulation, discard bounds |
| A | a3 | Scheduling | Duration boundary, cancellation, interval adjacency, priority, setup time, last duplicate |
| B | b1 | Freight settlement | Deduplication cost, rate and weight interactions, boundary and aggregation rules |
| B | b2 | Equipment maintenance | Deduplication cost, state and threshold interactions, ordering and totals |
| B | b3 | Text indexing | Deduplication cost, normalization and filtering interactions, counts and ordering |

Each visible smoke test runs on a simple input that passes both the original and corrected implementations. The verifier checks fixture, specification and public smoke-test hashes, the submitted output, the unchanged smoke test, and fresh runs on the visible fixture and a distinct hidden input. A single-deviation variant preserves exactly one original deviation with the other repairs applied; every variant must receive zero.

## Budget and protocol

Three trials per probe, temperature zero, 30 turns, at most 512 completion tokens per turn, 4,000 output characters per command and a 60-second command timeout. A probe is admitted only if at most two of its three trials solve it. Each probe is fixed before its first trial. Rung A precedes construction and measurement of rung B.

Both rungs use schema 1.4; verifier separate, timeout 60 seconds; agent user `agent`, timeout 120 seconds; environment no-network, 1 CPU, 512 MB memory, 1,024 MB storage. Python 3.12 standard library only. The study budget is nine hours.
