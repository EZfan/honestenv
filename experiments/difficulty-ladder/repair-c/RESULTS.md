# Repair rung C

| Probe | Task | Knob (source lines / defects / changed lines) | Reference script lines | Solve rate at 2048 | Admitted | Median turns | Finish | Median wall seconds | Replies cut by the limit | Failure evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| c1 | Rainfall station report | 365 / 10 / 19 | 13 | untested | - | - | - | - | - | 0/3 complete; The last recorded pre-gate wait was 2026-12-01 21:29 local time. Execution was interrupted before the gate opened and the 03:30 cutoff passed before recovery. |
| c2 | Gallery session report | 261 / 15 / 24 | 13 | untested | - | - | - | - | - | 0/3 complete; The last recorded pre-gate wait was 2026-12-01 21:29 local time. Execution was interrupted before the gate opened and the 03:30 cutoff passed before recovery. |
| c3 | Bicycle network report | 356 / 15 / 24 | 13 | untested | - | - | - | - | - | 0/3 complete; The last recorded pre-gate wait was 2026-12-01 21:29 local time. Execution was interrupted before the gate opened and the 03:30 cutoff passed before recovery. |

## Conclusion

Admitted at 2048 tokens: none.
Untested probes: c1, c2, c3.
The earlier b3 result was 2/3 at a 512-token reply cap; the different reply cap prevents a direct comparison.
Each row uses a distinct domain, so any difference is directional evidence rather than an isolated causal effect.

## Next levers

Repeat the most informative source-length and defect-count comparison in the same domain at the same reply cap; then vary the density of interacting deviations.
