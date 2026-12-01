# Reply-budget control

The frozen protocol is unchanged except for the reply limit: 2048 rather than 512 tokens per reply. One local model is served through an OpenAI-compatible endpoint with thinking disabled. Admission at 2048 means only that at most two of three trials solved the task.

| Slice | Probe | Solve rate at 512 | Solve rate at 2048 | Admitted at 2048 | Median turns | Finish | Median wall seconds | Replies cut by the limit | Failure evidence at 2048 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| repair | b3 | 2/3 | 2/3 | yes | 18 | done: 2, max-turns: 1 | 228.142 | 0 | T1: file inspection at 1,2,3,4,5, identical command at 10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0 |
| rules | b1 | 0/3 | 2/3 | yes | 30 | done: 1, max-turns: 2 | 635.077 | 0 | T1: file inspection at 2,3, file writes at 1, max-turns at 30; reward 1.0; T2: file inspection at 2,3, file writes at 1, identical command at 29,30, max-turns at 30; reward 1.0; T3: file inspection at 2, file writes at 1, done at 11; reward 0.0 |
| rules | b2 | 0/3 | 0/3 | yes | 30 | max-turns: 3 | 900.928 | 0 | T1: file inspection at 1, file writes at 3, identical command at 12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0; T2: file inspection at 1, file writes at 3, identical command at 8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0; T3: file inspection at 1, file writes at 3, identical command at 6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0 |
| rules | b3 | 0/3 | 0/3 | yes | 30 | max-turns: 3 | 73.111 | 0 | T1: nonzero command exit at 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, invalid tool markup at 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, file inspection at 1,2, identical command at 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0; T2: nonzero command exit at 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, invalid tool markup at 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, file inspection at 1,2, identical command at 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0; T3: nonzero command exit at 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, invalid tool markup at 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, file inspection at 1,2, identical command at 3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30, max-turns at 30; reward 0.0 |

## Conclusion

Of the 4 selected probes admitted at 512 tokens, 4 were measured at 2048 tokens. 4 remained admitted and 0 solved all three trials; 0 were not measured.

The task packages and their independent implementation checks are the frozen versions.
