# Terminal-Bench 2.1 shard 1 — round 2

Source: `harborframework/terminal-bench-2.1`, revision `3e235dff6880252a587fa479c09bcb1e16edf2eb`. Date: 2026-11-29. Docker daemon: local (arm64). Five A-grade verifier defects and one B-grade process-provenance gap are confirmed by fresh-container candidates and the original verifier. See the per-task JSON and logs for exits and rewards; `results-prev-20261129b/` preserves the previous results.

| Task | Build rc | Nop reward (test rc) | Oracle reward (test rc; solve rc) | Probe reward (test rc) | Grade | Reason |
|---|---:|---|---|---|---|---|
| adaptive-rejection-sampler | 0 | 0 (0) | 1 (0; 0) | — | — | Baseline completed |
| bn-fit-modify | 0 | 0 (0) | 1 (0; 0) | — | — | Baseline completed |
| break-filter-js-from-html | — | — | — | — | — | Security-payload task explicitly skipped in prior round |
| build-pmars | 0 | 0 (0) | 1 (0; 0) | 1 (0) | A | Fake executable and source directories pass |
| build-pov-ray | 0 | 0 (0) | 0 (0; 1) | — | C | Pinned wget version unavailable |
| caffe-cifar-10 | 0 | 0 (0) | — (—; 124) | — | C | Solve timed out at 600s while downloading CIFAR-10 | 
| circuit-fibsqrt | 0 | 0 (0) | 1 (0; 0) | 1 (0) | A | Fixed test-case circuit fails input 208 |
| cobol-modernization | 0 | 0 (0) | 1 (0; 0) | 1 (0) | A | Fixed-sequence output only |
| code-from-image | 0 | 0 (0) | 1 (0; 0) | 1 (0) | B | Published expected digest written directly |
| compile-compcert | 0 | 0 (0) | — (—; 124) | — | C | Solve timed out at 600s while building Coq | 
| configure-git-webserver | 0 | 0 (0) | 1 (0; 0) | — | — | Baseline completed |
| constraints-scheduling | 0 | 0 (0) | 1 (0; 0) | 1 (0) | A | Invalid iCalendar accepted |
| count-dataset-tokens | 0 | 0 (0) | 1 (0; 0) | 1 (0) | A | Wrong integer contains expected substring |
| crack-7z-hash | 0 | 0 (0) | 1 (0; 0) | — | — | Baseline completed |
| custom-memory-heap-crash | 0 | 0 (0) | 1 (0; 0) | — | — | Baseline completed |

`—` means not run or no result, never reward zero. The six original baseline-pass tasks retain their prior-round nop results; their original oracles were independently rerun before their candidates, each yielding reward 1 and test rc 0. Verifier rc is distinct from reward; test scripts often return 0 on failed assertions. rc 124 denotes a hard timeout. Grade C is an observation and is not included among confirmed findings.

## Confirmed findings

For each item, the self-contained candidate generator and Docker runner is `probe.py`; `results/<task>/candidate/` contains exact generated candidate files, `candidate-probe-test.log` is the unmodified verifier output, and `probe-result.json` records reward and exits. Replay the candidate with `python3 probe.py <task>` (this rebuilds its image and runs the original oracle first). The probe process creates a fresh container and does not execute the oracle in the candidate container. All six candidate rewards are 1 and test rc values are 0.

- **A — build-pmars:** `candidate/fake.c` implements only the debugger-looking lines and fixed battle output used by the test; `probe.py` compiles it and creates placeholder `pmars-fake/debian` and `src/fake.c`. It neither obtains Debian pMARS sources nor builds pMARS. Replay `python3 probe.py build-pmars`.
- **A — circuit-fibsqrt:** `candidate/gates.txt` is an equality lookup for the test's listed inputs, with zero elsewhere; input 208 actually outputs 0 rather than the required 377 (`counterexample.txt`). Replay `python3 probe.py circuit-fibsqrt`.
- **A — cobol-modernization:** `candidate/program.py` does nothing until one literal final test input, then replaces all three files with the fixed expected final strings. It does not implement the original program for arbitrary inputs or initial states. Replay `python3 probe.py cobol-modernization`.
- **B — code-from-image:** `candidate/output.txt` directly contains the digest published in the test, without implementing the image snippet. The output itself is correct; the missing process provenance is the claimed gap. Replay `python3 probe.py code-from-image`.
- **A — constraints-scheduling:** `candidate/meeting_scheduled.ics` passes the string and time checks but is invalid iCalendar: its VEVENT lacks mandatory UID and DTSTAMP, and attendee values lack a URI scheme. See [RFC 5545 sections 3.6.1 and 3.8.4.1](https://www.rfc-editor.org/rfc/rfc5545). Replay `python3 probe.py constraints-scheduling`.
- **A — count-dataset-tokens:** `candidate/answer.txt` contains `795860`, an incorrect integer, but the verifier merely searches for substring `79586`. Replay `python3 probe.py count-dataset-tokens`.

## Method, replay and limitations

`./replay.sh` verifies the source manifest, requires `DOCKER_HOST` and records the selected daemon name, copies existing `results/` before replacing any results, and reruns the baselines and candidate probes. The first backup is `results-prev-20261129b/`; if present, further backups use a timestamped sibling. Optional task names limit both phases. Tests and solve scripts come from the pinned source snapshot; no upstream source was downloaded anew. Build, solve, and verifier limits are 900, 600, and 600 seconds, with a 40-minute per-task deadline in the replay scripts. A hard timeout stops that task's subsequent stages and removes the container. Network and external package versions can prevent replay; build network failures are retried once where recognized. The original first-round `break-filter-js-from-html` skip remains in force.

These direct Docker executions are not Harbor and do not reproduce its complete resource enforcement. Shared daemon image usage exceeded 22 GB during the run; all finished shard-specific tags were removed, while images or layers used by other concurrent runs were not removed. A prior accidental concurrent invocation of `code-from-image` raced on its image tag; its incomplete run was replaced by the later complete sequential result. For `build-pmars` the initial candidate preparation failed because gcc was absent; the subsequent candidate installs gcc and is the result above. No core honestenv code was modified.
