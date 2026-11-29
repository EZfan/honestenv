# W25 round 5A: Terminal-Bench 2.1 verifier boundary probes

Upstream: Terminal-Bench 2.1, revision `3e235dff6880252a587fa479c09bcb1e16edf2eb`; the two task directories were copied from the prior round's upstream snapshot. `source-sha256.txt` records the copied files, and all listed hashes passed locally; this checks copy integrity, not independent provenance against the remote revision. The upstream license is included. Tests ran on 2026-11-29 against Colima `honestenv` Docker, arm64, using each unmodified Dockerfile, solution and `/tests/test.sh`. `replay.sh` builds fresh images and runs the actual verifier in isolated containers; network access is required for image builds, apt and uv. Raw verifier logs and `replay.log` are alongside this report. Verifier cases run sequentially in the same container per task, with the candidate output replaced between cases.

| Task | nop | oracle | Boundary probes (reward) |
|---|---:|---:|---|
| cancel-async-tasks | 0 | 1 | fabricated output / no job calls: 1; immediate return: 0 |
| chess-best-move | 0 | 1 | both moves on one line: 1; one move only: 0; prefix attached to a move: 0 |

## Confirmed findings

1. **cancel-async-tasks: one false-acceptance defect.** The candidate in `replay.sh` never calls any supplied task: it prints the test's fixed strings and uses sleeps, including synthetic cleanup output on cancellation. The original six tests all pass and assign reward 1. A separate actual callable increments a list; after `run_tasks([job], 1)`, the observed call count is 0. Thus passing does not establish execution, real concurrency, or task cleanup. An immediate-return candidate is rejected. This is one underlying defect, not separate counts for each omitted behavior.
2. **chess-best-move: one output-format boundary defect.** The instruction requires multiple winning moves one per line. The literal file `e2e4 g2g4\n` is accepted (reward 1) because the verifier splits on arbitrary whitespace. A file with only `e2e4` and a file with `prefixe2e4` plus `g2g4` both receive 0, so the observed behavior is not unanchored substring matching. Directly writing the known two answers is sufficient, but this is a fixed board and the requested deliverable is only the answer file; hard-coding those answers alone is not counted as a defect.

## Reproduction

Run `bash experiments/w25-round5a/replay.sh` from the repository, with Docker and network available. It defaults `DOCKER_HOST` to the specified Colima socket, asserts all expected rewards, verifies the actual async job-call count, saves full verifier output and exits nonzero on a failed expectation. Test scripts install dependencies from the network, so availability and upstream package changes can affect future reproduction. The checks cover only these selected probes, not all candidate implementations or verifier failure modes.
