# Repair difficulty ladder

| Rung | Probe | Task | Knob (source lines / defects / changed lines) | Reference script lines | Solve rate | Admitted | Median turns | Finish | Median wall s | Failure modes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | a1 | Account charge report | 151 / 6 / 12 | 13 | 3/3 | False | 9 | done: 3 | 55.899 | None |
| A | a2 | Lot inventory report | 151 / 6 / 12 | 13 | 3/3 | False | 10 | done: 3 | 82.279 | None |
| A | a3 | Room allocation report | 154 / 6 / 12 | 13 | 3/3 | False | 9 | done: 3 | 53.229 | None |
| B | b1 | Freight settlement report | 271 / 10 / 20 | 13 | 0/3 | True | 22 | done: 2, max-turns: 1 | 186.028 | trial 1: truncated reply 10,11; truncated output 2,5; source read 2,3,14; done at turn 22; trial 2: truncated reply 9; truncated output 2,5; source read 2,3; done at turn 17; trial 3: truncated reply 10,16; truncated output 2,5; source read 2,3; command timeout 13,15; nonzero command exit 13,15; max-turns at turn 30 |
| B | b2 | Equipment maintenance report | 254 / 10 / 19 | 13 | 3/3 | False | 16 | done: 3 | 140.717 | None |
| B | b3 | Text collection index | 245 / 10 / 16 | 13 | 2/3 | True | 30 | max-turns: 3 | 449.548 | trial 1: truncated reply 10,11; truncated output 2,5; source read 2,3; command timeout 16; nonzero command exit 13,16; max-turns at turn 30 |

## Conclusion

Rung A: 151–154 lines, 6 deviations; 9/9 solved trials, 0/3 measured probes admitted.
Rung B: 245–271 lines, 10 deviations; 5/9 solved trials, 2/3 measured probes admitted.

Admitted probes: b1, b3.
Untested probes: none.

## Independent implementation comparison

b1: 0/3 independent implementations matched the visible, hidden and smoke outputs.
b3: 1/1 independent implementations matched the visible, hidden and smoke outputs.
The independent implementations applied the 20,000-cent cap to the insurance charge rather than the declared value. The reference applies it to the declared value before multiplying by the basis-point rate. The insurance sentence in the specification does not distinguish these readings explicitly. The probe meets the numerical admission criterion but fails independent implementation agreement; its difficulty is unconfirmed. The task was not changed after measurement.

## Next levers

Separate source size, deviation count, interacting deviations and the cost of the original algorithm in a controlled comparison. Hold the fixture definition fixed while testing a third rung of 350 source lines and 15 deviations.
