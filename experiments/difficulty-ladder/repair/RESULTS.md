# Repair difficulty ladder

| Rung | Probe | Task | Knob (source lines / defects / changed lines) | Reference script lines | Solve rate | Admitted | Median turns | Finish | Median wall s | Failure modes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | a1 | Account charge report | 151 / 6 / 12 | 13 | 3/3 | False | 9 | done: 3 | 55.899 | None |
| A | a2 | Lot inventory report | 151 / 6 / 12 | 13 | 3/3 | False | 10 | done: 3 | 82.279 | None |
| A | a3 | Room allocation report | 154 / 6 / 12 | 13 | 3/3 | False | 9 | done: 3 | 53.229 | None |
| B | b1 | Freight settlement report | 271 / 10 / 20 | 13 | untested | - | - | - | - | - |
| B | b2 | Equipment maintenance report | 254 / 10 / 19 | 13 | untested | - | - | - | - | - |
| B | b3 | Text collection index | 245 / 10 / 16 | 13 | untested | - | - | - | - | - |

## Conclusion

Rung A: 151–154 lines, 6 deviations; 9/9 solved trials, 0/3 measured probes admitted.
Rung B: not measured.

Admitted probes: none.
Untested probes: b1, b2, b3.

## Next levers

Separate source size, deviation count, interacting deviations and the cost of the original algorithm in a controlled comparison. Hold the fixture definition fixed while testing a third rung of 350 source lines and 15 deviations.
