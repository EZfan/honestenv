# Harder machine-session probes

The probes keep [a2's generator](tasks/a2/environment/generate.py) and [m12's rules 1 through 12](tasks/m12/instruction.md). Each verifier checks the SHA-256 digests of the input and the exact output bytes. The input is `/app/signals.json`. The output is `/app/sessions.json`, a compact JSON array of `[machine, start minute, close minute, mode]` records sorted by those fields, without a trailing newline.

## Cumulative rules

Apply the new rules during session construction, before the duration filters, test cap, and merge. Each probe includes the preceding probes' rules.

### [h1](tasks/h1/instruction.md) adds rule 13

When a test start closes an open normal session, save that normal session's start and current deadline. If a normal-mode pulse arrives while this test is open and at or before the saved deadline, cancel the test and undo the normal close. Restore the normal session with its saved deadline and apply rule 7 to this pulse. Do not replay earlier signals. Forget the saved session when the test closes or is canceled.

### [h2](tasks/h2/instruction.md) adds rule 14

If a test-mode pulse arrives during an open normal session, look at the very next retained signal for that machine. If it is a test start no more than six minutes later, move that start back to the pulse minute. Replace the pulse with the test start and skip the later start, even if the normal deadline falls between them. Use the pulse minute for the normal close and the new test deadline calculation. Save the normal session under rule 13 without extending its deadline for this pulse.

### [h3](tasks/h3/instruction.md) adds rule 15

While a test still has a saved normal session, a stop at or before the test deadline closes the test as usual. If the test would instead expire, close at a new start, or close at end of input, cancel the test and undo the normal close before that happens. Restore the saved normal session with its original start and saved deadline. Do not replay signals or undo rule 14's consumption of the later start. Apply rule 6 again and process the triggering signal normally, or apply rule 9 at end of input.

## Fixture examples

- On `r10`, the pulse at minute 43 lands on the saved deadline. Rule 13 undoes the test start at 39. The pulses at 43 and 47 extend the normal session to 51.
- On `r19`, the test start at 86 confirms the pulse at 80, even though the normal deadline was 85. Rule 14 gives h2 a normal session from 73 to 80 and a capped test from 80 to 84. In h3 the test expires without a stop. Rule 15 restores the normal session through 85.
- On `r1`, a new normal start at 13 cancels the test that began at 9 in h3. The restored session now lasts five minutes. It survives rule 10 and merges with its successor into `["r1",8,25,"normal"]`.

## Gate results

Static checks cover schema, lint, and factory policy. Docker columns show Harbor rewards. Each omission disables one rule's transition while leaving the other transitions active. Every variant exited successfully and wrote sorted, compact JSON before the verifier rejected it.

| Probe | Static | Reference | Missing | Naive | Omit 13 | Omit 14 | Omit 15 | Docker oracle | Docker nop |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| h1 | pass | accept | reject | reject | reject | n/a | n/a | 1 | 0 |
| h2 | pass | accept | reject | reject | reject | reject | n/a | 1 | 0 |
| h3 | pass | accept | reject | reject | reject | reject | reject | 1 | 0 |

No model measurement was run for these probes. Their effect on solve rates is unknown.

## Reproduce the checks

Run the commands from the repository root with Python, honestenv, Harbor, and Docker available.

```bash
set -euo pipefail
export DOCKER_HOST=unix:///var/run/docker.sock
rules=experiments/difficulty-ladder/rules
for probe in h1 h2 h3; do
    honestenv check "$rules/tasks/$probe" --static-only
    honestenv check "$rules/tasks/$probe"
done
sed -n '/^```python$/,/^```$/p' "$rules/HARDER.md" | sed '1d;$d' | python -
```

The last command runs the checks below. It replaces `/app/` with a temporary working directory in copies of the scripts held in memory. Each case starts without an output file. The verifier must report the expected reason for each rejection.

```python
import json
import subprocess
import tempfile
from pathlib import Path

rules = Path('experiments/difficulty-ladder/rules')
conditions = {
    13: "if interrupted and mode == 'normal'",
    14: "if (kind == 'pulse' and mode == 'test'",
    15: "if interrupted and (signal is None",
}
for level in range(1, 4):
    probe = f'h{level}'
    task = rules / 'tasks' / probe
    generator = (task / 'environment/generate.py').read_bytes()
    naive = (rules / f'naive/{probe}.sh').read_bytes()
    assert generator == (rules / 'tasks/a2/environment/generate.py').read_bytes()
    assert naive == (rules / 'naive/a2.sh').read_bytes()
    reference = (task / 'solution/solve.sh').read_text()
    verifier = (task / 'tests/verify.py').read_text()
    cases = {'reference': reference, 'missing': '', 'naive': naive.decode()}
    for number in range(13, 13 + level):
        condition = conditions[number]
        assert reference.count(condition) == 1
        cases[f'without {number}'] = reference.replace(condition, 'if False and ' + condition[3:])
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run(['python', '-'], input=generator.replace(b'/app/', b'./'), cwd=directory, check=True)
        output = Path(directory) / 'sessions.json'
        for name, source in cases.items():
            output.unlink(missing_ok=True)
            if source:
                subprocess.run(['sh'], input=source.replace('/app/', './'), cwd=directory, text=True, check=True)
                rows = json.loads(output.read_bytes())
                assert rows and rows == sorted(rows) and all(len(row) == 4 for row in rows)
                assert output.read_text() == json.dumps(rows, separators=(',', ':'))
            result = subprocess.run(['python', '-', 'sessions.json'], input=verifier.replace('/app/', './'),
                                    cwd=directory, text=True, capture_output=True)
            expected = {'reference': '', 'missing': 'MISSING_OUTPUT'}.get(name, 'OUTPUT_MISMATCH')
            assert (result.returncode, result.stderr.strip()) == (int(bool(expected)), expected), (probe, name, result)
            print(probe, name, expected or 'accepted')
```
