# Repair rung C

| Probe | Task | Knob (source lines / defects / changed lines) | Reference script lines | Solve rate at 2048 | Admitted | Median turns | Finish | Median wall seconds | Replies cut by the limit | Failure evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| c1 | Rainfall station report | 365 / 10 / 19 | 13 | 0/3 | True | 30 | max-turns: 3 | 377.825 | 0 | T1: truncated command output at 2,6, file inspection at 1,2,3,4,5,6, identical command at 14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0; T2: truncated command output at 2,6, file inspection at 1,2,3,4,5,6, identical command at 14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0; T3: truncated command output at 2,6, file inspection at 1,2,3,4,5,6, identical command at 14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0 |
| c2 | Gallery session report | 261 / 15 / 24 | 13 | 3/3 | False | 9 | done: 3 | 104.025 | 0 | T1: truncated command output at 2, file inspection at 1,2,3,4,7,8, file writes at 5, done at 9; reward 1.0; T2: truncated command output at 2, file inspection at 1,2,3,4,7,8, file writes at 5, done at 9; reward 1.0; T3: truncated command output at 2, file inspection at 1,2,3,4,7,8, file writes at 5, done at 9; reward 1.0 |
| c3 | Bicycle network report | 356 / 15 / 24 | 13 | 0/3 | True | 30 | max-turns: 3 | 348.153 | 3 | T1: 2048-token truncation at 6, truncated command output at 2, command timeout at 8, nonzero command exit at 8, file inspection at 1,2,3,4,5,9, identical command at 14,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0; T2: 2048-token truncation at 6, truncated command output at 2, command timeout at 8, nonzero command exit at 8, file inspection at 1,2,3,4,5,9, identical command at 14,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0; T3: 2048-token truncation at 6, truncated command output at 2, command timeout at 8, nonzero command exit at 8, file inspection at 1,2,3,4,5,9, identical command at 14,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0 |

## Conclusion

Admitted at 2048 tokens: c1, c3.
The earlier b3 result was 2/3 at a 512-token reply cap and 2/3 in the separately run 2048-token reply-budget control.
Each row uses a distinct domain, so any difference is directional evidence rather than an isolated causal effect.
c1 solved 0/3 at the 2048-token cap.
c2 solved 3/3 at the 2048-token cap.
c3 solved 0/3 at the 2048-token cap.
The three trials of c1, c2 and c3 issued the same command at every turn, so each solve rate above describes one trajectory observed three times.
Settings meeting the numerical criterion: source length only, both dimensions.
Among 6 unsuccessful trials, 6 contained runs of at least three identical commands and 6 contained no detected file-writing command. Invalid tool markup occurred in 0 and completion with reward zero in 0.
Admission counts verifier rewards. Command loops, reply truncation and malformed commands are execution failure modes; the records do not isolate implementation difficulty from those failures.

## Docker gates

| Probe | Oracle | Nop | Naive | Zero-reward single-deviation variants | Reference seconds | Performance variant timeout |
| --- | --- | --- | --- | --- | --- | --- |
| c1 | 1.0 | 0.0 | 0.0 | 10/10 | 0.689 | 60.047 s |
| c2 | 1.0 | 0.0 | 0.0 | 15/15 | 0.776 | 60.047 s |
| c3 | 1.0 | 0.0 | 0.0 | 15/15 | 0.978 | 60.049 s |

## Independent implementation comparison

c1: 1/1 attempts matched visible, hidden and smoke outputs byte for byte.
c2: 1/1 attempts matched visible, hidden and smoke outputs byte for byte.
c3: 1/1 attempts matched visible, hidden and smoke outputs byte for byte.

## Next levers

Repeat the most informative source-length and defect-count comparison in the same domain at the same reply cap; then vary the density of interacting deviations.
