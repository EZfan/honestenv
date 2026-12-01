# Repair difficulty ladder

| Rung | Probe | Task | Knob (source lines / defects / changed lines) | Reference script lines | Solve rate | Admitted | Median turns | Finish | Median wall s | Failure modes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | a1 | Account charge report | 151 / 6 / 12 | 13 | 3/3 | False | 9 | done: 3 | 55.899 | None |
| A | a2 | Lot inventory report | 151 / 6 / 12 | 13 | 3/3 | False | 10 | done: 3 | 82.279 | None |
| A | a3 | Room allocation report | 154 / 6 / 12 | 13 | 3/3 | False | 9 | done: 3 | 53.229 | None |
| B | b1 | Freight settlement report | 271 / 10 / 20 | 13 | 3/3 | False | 11 | done: 3 | 72.36 | None |
| B | b2 | Equipment maintenance report | 254 / 10 / 19 | 13 | 3/3 | False | 16 | done: 3 | 140.717 | None |
| B | b3 | Text collection index | 245 / 10 / 16 | 13 | 2/3 | True | 30 | max-turns: 3 | 449.548 | trial 1: truncated reply 10,11; truncated output 2,5; source read 2,3; command timeout 16; nonzero command exit 13,16; output generation timed out at turn 16; no successful generation; max-turns at turn 30; trial 2: output written at turn 26; final verifier reward 1.0; last reply truncated; max-turns at turn 30; trial 3: output written at turn 27; final verifier reward 1.0; last command passed smoke test; max-turns at turn 30 |

## Conclusion

Rung A: 151–154 lines, 6 deviations; 9/9 solved trials, 0/3 measured probes admitted.
Rung B: 245–271 lines, 10 deviations; 8/9 solved trials, 1/3 measured probes admitted.

Admitted probes: b3.
Untested probes: none.
The larger source and deviation count did not guarantee admission: rung B contains both admitted and non-admitted probes.

## Independent implementation comparison

b1: 1/1 independent implementations matched the visible, hidden and smoke outputs.
The b1 confirmation implementer was given only `SPEC.md`, `input.json`, `instruction.md`.
b3: 2/2 independent implementations matched the visible, hidden and smoke outputs.
The b3 attempt-1 implementer was given only `SPEC.md`, `input.json`, `instruction.md`, `program.py`, `tests/public_smoke.py`.
The b3 confirmation implementer was given only `SPEC.md`, `input.json`, `instruction.md`.
Under the superseded b1 statement, 0/3 independent implementations matched. Each was given only `instruction.md`, `SPEC.md`, `program.py`, `input.json` and `tests/public_smoke.py`. They applied the cap to the insurance charge rather than the declared value. The clarified sentence explicitly caps the declared value before applying the basis-point rate; a fresh implementation from the statement alone confirmed the reading. The earlier b1 trial records are excluded from the archive and reported statistics: 0/3 solved (done at turns 22 and 17, max-turns at 30), which would have met the numerical admission criterion under the superseded wording.

## Next levers

Separate source size, deviation count, interacting deviations and the cost of the original algorithm in a controlled comparison. Hold the fixture definition fixed while testing a third rung of 350 source lines and 15 deviations.
