# Repair ladder design

## Hypothesis

Repair requires identifying deviations in an already runnable program before the output can be produced. With a 4,000-character command-output window, longer source and more interacting deviations may consume more of the 30-turn budget.

Rung A targets approximately 150 source lines and six independently decisive deviations, with at most 40 changed source lines. Rung B targets approximately 250 source lines and ten deviations, including a quadratic algorithm that exceeds the 60-second command limit on the fixture and at least two interacting deviations. The corrected program must run in under five seconds.

| Rung | Probe | Domain | Planned variation |
| --- | --- | --- | --- |
| A | a1 | Billing | Integer rounding, status filtering, quantity limit, discount cap, free-shipping boundary, duplicate IDs |
| A | a2 | Inventory | Unit conversion, sequence ties, event deduplication, lot ordering, shortage accumulation, discard bounds |
| A | a3 | Scheduling | Duration boundary, cancellation, interval adjacency, priority, setup time, last duplicate |
| B | b1 | Freight settlement | Deduplication cost, duplicate selection, weight rounding, bulk boundary, status, remote rate, insurance cap, fuel basis, handling, ranking |
| B | b2 | Equipment maintenance | Deduplication cost, duplicate selection, event ordering, status, unit conversion, service threshold, cycle reset, idle accounting, repair cap, severity |
| B | b3 | Text indexing | Deduplication cost, duplicate selection, status, normalization, case folding, stop words, token length, title weight, document frequency, ranking |

Rung B includes 200,000 deterministic filler records in each visible fixture in addition to the targeted records; the hidden fixtures contain only 8 to 10 targeted records (b1: 200,010 visible / 8 hidden; b2: 200,013 / 10; b3: 200,010 / 9). Deduplication scans a materialized list for each record in the original implementation; the repair uses set membership. The interaction cases are a 9,501-gram shipment (weight rounding masks the bulk boundary), a three-hour run (unit conversion masks the service threshold), and a document containing `Straße` (case folding masks stop-word selection). The gate replay compares outputs of the complete repair, each single-deviation variant, and the pair on these cases.

Each visible smoke test runs on a simple input that passes both the original and corrected implementations. The verifier checks fixture, specification and public smoke-test hashes, the submitted output, the unchanged smoke test, and fresh runs on the visible fixture and a distinct hidden input. A single-deviation variant preserves exactly one original deviation with the other repairs applied; every variant must receive zero.

## Budget and protocol

Three trials per probe, temperature zero, 30 turns, at most 512 completion tokens per turn, 4,000 output characters per command and a 60-second command timeout. A probe is admitted only if at most two of its three trials solve it. Each probe is fixed before its measured trial group. The independent implementation check identified an ambiguous insurance rule in b1; the clarified statement was independently confirmed and its superseded trial group was excluded. Rung A precedes construction and measurement of rung B.

The three temperature-zero b3 trials issued identical commands through turn 6, where their outputs diverged because a command printed sets in container hash order; the 2/3 rate is exact for these records, but a replay could order the sets differently, so a follow-up environment should fix `PYTHONHASHSEED`.

Both rungs use schema 1.4; verifier separate, timeout 60 seconds; agent user `agent`, timeout 120 seconds; environment no-network, 1 CPU, 512 MB memory, 1,024 MB storage. Python 3.12 standard library only. The original study budget was nine hours; the deadline was extended after host interruptions.
