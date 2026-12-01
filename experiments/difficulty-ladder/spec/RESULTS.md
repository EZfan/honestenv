# Specification length ladder

| Rung | Probe | Task | Lever (reference source lines) | Reference lines | Solve rate | ≤ 2/3 | Median turns | Finish distribution | Median wall s | Failure evidence |
| --- | --- | --- | --- | ---: | --- | --- | ---: | --- | ---: | --- |
| A | a1 | Stack machine | 120–180 | 133 | 0/3 | yes | 30 | max-turns: 3 | 907.0 | T1: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T2: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T3: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 |
| A | a2 | Warehouse booking ledger | 120–180 | 139 | 0/3 | yes | 30 | max-turns: 3 | 895.7 | T1: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T2: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T3: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 |
| A | a3 | Tile canvas | 120–180 | 138 | 0/3 | yes | 30 | max-turns: 3 | 907.7 | T1: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T2: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T3: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 |
| B | b1 | Expression language | 250–400 | 300 | 0/3 | yes | 30 | max-turns: 3 | 876.4 | T1: truncated turns 2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; file read turns 1; turn budget exhausted at 30 / T2: truncated turns 2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; file read turns 1; turn budget exhausted at 30 / T3: truncated turns 2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; file read turns 1; turn budget exhausted at 30 |
| B | b2 | Pattern matcher | 250–400 | 260 | 0/3 | yes | 30 | max-turns: 3 | 912.5 | T1: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T2: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 / T3: truncated turns 1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30; turn budget exhausted at 30 |
| B | b3 | Spreadsheet evaluator | 250–400 | 301 | untested | — | — | — | — | 1/3 complete; model run interrupted by host restart; recovery pending |

## Findings

All three A probes, B1 and B2 are below the admission threshold. All nine A trials and all three B2 trials exhausted the budget without executing a command; every reply was truncated. Each B1 trial read the visible fixtures in turn 1 and was truncated in turns 2–30. These failures do not establish that required file assembly caused the failure: no source-writing command was executed. B3 is not yet measured.

## Independent implementation check

Five fresh-context workers received only their probe specification and visible input/output bytes. Their archived source was run without editing against all registered cases, including those not included in the prompt. Matches: A1 10/10, A2 5/5, A3 5/5, B1 16/16, B2 13/13 (49/49 total). The exact prompts, implementations, input and output bytes are in `reimpl/`; `reimpl.json` records the SHA-256 digests and matching outcomes. Replay with `python experiments/difficulty-ladder/spec/reimpl/replay.py --verify-only`.

## Next levers

Before testing longer implementations, run a separate control with 40–60 reference lines and a shorter specification, recording whether the model executes its first command. Compare against 80–100 lines with the same task family and matched specification length. Keep the reply budget fixed and record the server-side reasoning configuration; the current trial records do not identify that configuration. A file-writing mechanism cannot be inferred from a run in which the model never writes a file.
