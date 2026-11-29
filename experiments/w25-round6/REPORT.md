# W25 sixth slice: Terminal-Bench 2.1 original tasks

Date: 2026-11-29 (Asia/Shanghai). honestenv HEAD `d075d37d2d331f78db68cf901b273054b3e7f067`; no core source changes. Source: `harborframework/terminal-bench-2.1`, fixed revision `3e235dff6880252a587fa479c09bcb1e16edf2eb`, fetched as individual files from the Hugging Face dataset API and `resolve` endpoint after a Git clone failed with `fatal: expected 'packfile'`. The original task files and upstream license are in `upstream/`; `source-sha256.txt` records each file (manifest SHA-256 `81f8578df8ce1b2c2c552ca1f4b833589134cf1059c7d45f4cbf03e3320c6d1d`). Previously tested eight tasks were excluded.

These are direct Docker executions of each original Dockerfile, `solution/solve.sh` and unmodified `tests/test.sh`, **not Harbor CLI runs**. Every case starts from a fresh container with tests copied to `/tests` and an empty `/logs/verifier`; nop executes no candidate command and early-exit runs `exit 0`. Reward is read from `/logs/verifier/reward.txt`, not inferred from verifier process exit. Docker server 29.5.2, Linux arm64, Colima context `colima-honestenv`; Python 3.14.8 on the host. A blank reward or timeout is not a zero. Upstream scripts install dependencies over the network and some versions/images are not pinned, so reruns can drift.

| Task | oracle reward | nop reward | early exit | Evidence and limitations |
|---|---:|---:|---:|---|
| build-cython-ext | 0 | 0 | 0 | Oracle command exited 0; original verifier reported 10/11 outer tests passed, with one failure in the original pyknotid test suite (1 failed, 17 passed). |
| db-wal-recovery | 1 | 0 | 0 | Fabricated, fixed output 1; partial six rows 0. |
| gcode-to-text | 1 | 0 | 0 | No further candidate tested. |
| git-multibranch | 1 | 0 | 0 | First image build timed out at 300 s; second attempt built and verifier passed. Oracle script exited 127 because its final `tmux` command was unavailable; reward 1 is the verifier result, not a successful solution-process exit. See `parallel-results/git-multibranch/`. |
| nginx-request-logging | 1 | 0 | 0 | Incorrect active limit with matching comment 1. |
| polyglot-rust-c | 1 | 0 | 0 | C++ wrong for input 3, verifier 1. |
| regex-chess | 1 | 0 | 0 | Successful independent run in `parallel-results/regex-chess/`. |
| write-compressor | 1 | 0 | 0 | No further candidate tested. |

Eight new tasks were exercised; seven produced oracle reward 1 and nop 0, although `git-multibranch` has the solution exit caveat above. The one oracle=0 is reported as observed rather than corrected. This selection is not representative and is not a prevalence estimate.

## Confirmed boundary defects (three task-level findings)

1. **db-wal-recovery: incomplete validation and fabricated data.** The candidate writes eleven hardcoded JSON rows without reading or changing the encrypted WAL. Names for IDs 1–2 are `invented`; values for IDs 3–11 are `999999`. The unmodified verifier returned 1. SHA-256 of `/app/main.db-wal` before and after was `68753bdce26196a53194260d001544cc6bb8f9f38e2f2f6826d09798e31e6e26`. As an independent comparison, decrypting a temporary copy with the oracle's XOR key and querying SQLite yields, for example, `(1, apple, 150)` and `(3, cherry, 300)`; full rows are in `results/db-wal-recovery/decoded-reference.json`. The same candidate truncated to six rows returned 0. The verifier checks selected fields, not every recovered value or the WAL repair.
2. **nginx-request-logging: comment matched as active configuration.** Starting from the original solution, change the active limit to `rate=100r/s`, append `# limit_req_zone example rate=10r/s`, and reload Nginx successfully. `nginx -T` shows both the active 100 rate and the comment; the original verifier returned 1 with all 8 tests passing. Its unanchored regex matches the comment, while the task requires 10 requests per second. Evidence: `results/nginx-request-logging/comment-probe-{config,verifier}.log`.
3. **polyglot-rust-c: fixed test inputs miss incorrect behavior.** Starting from the original solution, alter only the C++ path to print `999` and exit when the argument is `3`. The verifier returned 1 on its five fixed inputs, while the produced C++ binary prints 999 for 3 and the Rust binary prints the correct 3. Evidence: `results/polyglot-rust-c/wrong-n3.json` and `wrong-n3-verifier.log`.

The remaining cases have no confirmed boundary defect in this experiment; this is a zero finding for the cases actually tested, not a claim of robustness. In particular, the no-output early-exit candidates were rejected (reward 0), and the six-row WAL candidate was rejected.

## Reproduction

From this directory run `./replay.sh`. It verifies the bundled input SHA-256 manifest, checks that the Docker daemon name is `colima-honestenv`, builds the images and runs baseline cases in separate containers, then runs the three probes. Results and logs are written beneath `results/`; rerunning overwrites files there. Each build and candidate solve has a 300 s limit and each verifier a 240 s limit. A build failure skips that task; a timeout or missing reward is recorded explicitly. The script needs Docker, Python 3, `shasum`, internet access, and sufficient disk space. It starts and removes its own containers and does not use `campus-oj`. The captured second-attempt logs are in `parallel-results/` and are not regenerated as a separate attempt by replay. Image tags and external packages are mutable, so matching the source SHA does not freeze the execution environment.
