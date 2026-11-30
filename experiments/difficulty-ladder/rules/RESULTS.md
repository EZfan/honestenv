# Interacting rules: difficulty ladder

| Rung | Probe | Task | Rules | Reference lines | Solve rate | Admitted | Median turns | Finish | Median wall seconds | Failure evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | a1 | Allocate event tickets | 9 | 45 | 0/3 | yes | 30 | max-turns: 3 | 711.986 | T1: 512-token truncation at 1, file inspection at 3,5, identical command at 3,5, identical command at 4,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0; T2: 512-token truncation at 1, file inspection at 3,5, identical command at 3,5, identical command at 4,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0; T3: 512-token truncation at 1, file inspection at 3,5, identical command at 3,5, identical command at 4,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0 |
| A | a2 | Summarize machine sessions | 9 | 45 | 3/3 | no | 30 | done: 1, max-turns: 2 | 534.786 | T1: 512-token truncation at 1, file inspection at 3,5,7,9,11,13,15,17,19,21,23,25,27,29, identical command at 3,5,7,9,11,13,15,17,19,21,23,25,27,29, identical command at 4,6,8,10,12,14,16,18,20,22,24,26,28,30, max-turns at 30; reward 1.0; T2: 512-token truncation at 1, file inspection at 3,5,7,9,11,13,15,17,19,21,23,25,27,29, identical command at 3,5,7,9,11,13,15,17,19,21,23,25,27,29, identical command at 4,6,8,10,12,14,16,18,20,22,24,26,28,30, max-turns at 30; reward 1.0; T3: 512-token truncation at 1, file inspection at 3,5, identical command at 3,5, done at 6; reward 1.0 |
| A | a3 | Compute warehouse order charges | 9 | 45 | 3/3 | no | 30 | max-turns: 3 | 314.030 | T1: 512-token truncation at 2, file inspection at 1,4,6, identical command at 14,26, identical command at 15,27, identical command at 16,28, identical command at 17,29, identical command at 18,30, max-turns at 30; reward 1.0; T2: 512-token truncation at 2, file inspection at 1,4,6, identical command at 14,26, identical command at 15,27, identical command at 16,28, identical command at 17,29, identical command at 18,30, max-turns at 30; reward 1.0; T3: 512-token truncation at 2, file inspection at 1,4,6, identical command at 14,26, identical command at 15,27, identical command at 16,28, identical command at 17,29, identical command at 18,30, max-turns at 30; reward 1.0 |
| B | b1 | Assign staff to shifts | 16 | 90 | untested | — | — | — | — | — |
| B | b2 | Reconcile warehouse movements | 16 | 94 | untested | — | — | — | — | — |
| B | b3 | Resolve layered application profiles | 16 | 91 | untested | — | — | — | — | — |

## Conclusion

At nine interacting rules, one of three tasks met the admission threshold: ticket allocation (0/3). Machine sessions and order charges were 3/3; both had trials that reached the turn limit despite a passing output. Rung B has passed construction gates and awaits measurement. The six domains vary along with rule count, so a difference between the two rungs will not by itself identify a causal effect of count. An independent implementation check for the admitted task is pending.

## Next levers

Try 10–12 rules within the same domain, with the fixture size and output format held constant. At 16 rules, vary the number of cross-stage dependencies separately from the count of rules.
