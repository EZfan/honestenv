# Specification length ladder

## Hypothesis

Under a 512-token reply budget, longer reference implementations require more command turns to assemble. Implementations that cannot be expressed in a single short command may require several file writes, inspection and repair. The independent variable is the number of physical lines of the reference Python implementation (excluding the shell wrapper). Line count is a proxy, not a lower bound on the length of any correct implementation.

| Rung | Probe | Domain | Registered source-line interval | Variation |
| --- | --- | --- | --- | --- |
| A | a1 | Stack machine | 120–180 | Arithmetic, registers, control flow and exact error state |
| A | a2 | Booking ledger | 120–180 | Atomic capacity, allocation and eviction operations |
| A | a3 | Tile canvas | 120–180 | Local coordinates, clipping, state stack and transforms |
| B | b1 | Expression language | 250–400 | Tokenization, parsing, evaluation and diagnostics |
| B | b2 | Pattern matcher | 250–400 | Pattern parsing, ordered matching and exact spans |
| B | b3 | Spreadsheet evaluator | 250–400 | Formula parsing, cell dependency and cycle detection |

Reference implementations are ordinary Python without generated padding. Each task requires the program and its visible-case stdout. The image contains only a deterministic visible input and its exact expected output. The verifier checks their hashes first, then the submitted output and the program against visible and withheld cases. The submitted program runs as the unprivileged image user, with a per-case three-second timeout. The baseline writes the visible result for every input.

## Protocol

Three trials per probe, 30 turns each, temperature zero, 512 completion tokens per turn, 4,000 command-output characters and 60 seconds per command. The locally served Qwen3.8-27B model is evaluated with the existing trial prompt. Admission requires at most two passing trials out of three. The raw model identifier is replaced by the descriptive label in the archived records; the remaining fields are preserved.

Each task uses schema 1.4, a separate verifier environment (60 seconds), an agent timeout of 120 seconds, an unprivileged agent user, one CPU, 512 MB memory, 1,024 MB storage and no network. The Python 3.12 slim base image is fixed by digest. The reference shell runs in a new container to record command runtime; the task check also requires the oracle score of 1 and no-op score of 0. The visible-case-only baseline must receive 0.

A precedes B. Each task is frozen after its first trial. A failed gate is a construction defect; at most three construction attempts are allowed before reporting a task untested. The study budget is nine hours; incomplete trials are not scored. A new-context independent implementation check is required for each admitted probe.
