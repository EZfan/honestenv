# Specification length ladder

| Rung | Probe | Task | Lever (reference source lines) | Reference lines | Solve rate | ≤ 2/3 | Median turns | Finish distribution | Median wall s | Failure evidence |
| --- | --- | --- | --- | ---: | --- | --- | ---: | --- | ---: | --- |
| A | a1 | Stack machine | 120–180 | 133 | 0/3 | yes | 30 | max-turns: 3 | 907.0 | T1: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T2: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T3: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 |
| A | a2 | Warehouse booking ledger | 120–180 | 139 | 0/3 | yes | 30 | max-turns: 3 | 895.7 | T1: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T2: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T3: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 |
| A | a3 | Tile canvas | 120–180 | 138 | 0/3 | yes | 30 | max-turns: 3 | 907.7 | T1: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T2: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T3: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 |
| B | b1 | Expression language | 250–400 | 300 | untested | — | — | — | — | not yet measured |
| B | b2 | Pattern matcher | 250–400 | 260 | untested | — | — | — | — | not yet measured |
| B | b3 | Spreadsheet evaluator | 250–400 | 301 | untested | — | — | — | — | not yet measured |

## Findings

All three A probes are below the admission threshold. All nine trials exhausted the turn budget without executing a command; every reply was truncated. This establishes measured failure at the lower rung, but does not establish that required file assembly caused the failure. Rung B is not yet measured.

## Next levers

To be determined after the registered trials.
