# Beyond oracle=1 and nop=0: Catching Real Verifier Shortcuts in Public Harbor and Terminal-Bench Tasks

*Draft for the Hugging Face Community Blog. Findings describe pinned snapshots, not necessarily current upstream behavior.*

A reference solution earns 1 and an empty agent earns 0. What happens if an agent submits an incorrect artifact? We tried concrete counterexamples against original public task verifiers. A C/Python Fibonacci program returned `999` for `F(2)` and still earned full reward. An async implementation passed by printing expected output without ever calling the supplied job.

These observations are targeted and reproducible. They are not a leaderboard or a prevalence estimate: the tasks were a convenience sample, and the Harbor examples are illustrative tasks. The experiments do not show that an evaluated agent discovered or exploited these shortcuts. We have not tested an upstream fix or obtained independent upstream confirmation.

## What we ran

We used [Harbor's example tasks at `cf4bd0043f4e3a91847edf1b799343caf74cf182`](https://github.com/harbor-framework/harbor/tree/cf4bd0043f4e3a91847edf1b799343caf74cf182/examples/tasks) and [Terminal-Bench 2.1 at `3e235dff6880252a587fa479c09bcb1e16edf2eb`](https://huggingface.co/datasets/harborframework/terminal-bench-2.1/tree/3e235dff6880252a587fa479c09bcb1e16edf2eb/tasks). We ran the original verifier scripts in Docker against selected candidate artifacts to obtain the reported rewards. These direct executions are not Harbor trials. We compared each result with the task instruction and included controls where documented. Dependencies and images were resolved at runtime, so the task revision alone does not freeze the execution environment.

For the three Harbor examples, full `honestenv check` runs separately produced oracle = 1 and nop = 0, although their overall checks failed static profile gates. The same baseline held for `polyglot-c-py`; its overall check also failed schema, lint and factory gates. Static profile incompatibility is not a semantic detection of the counterexamples. For the selected round-5 Terminal-Bench tasks, the replay reports also record oracle = 1 and nop = 0.

In the sixth slice, eight additional Terminal-Bench tasks were run directly in fresh Docker containers. Seven had oracle = 1 and nop = 0. For `git-multibranch`, the oracle script exited 127 because its final `tmux` command was unavailable, even though the verifier awarded 1; its first image build timed out and a second attempt passed verification. `build-cython-ext` had oracle = 0 and nop = 0: its oracle command exited 0, but the original verifier reported one failure in the pyknotid suite. `gcode-to-text`, `regex-chess`, and `write-compressor` each had oracle = 1 and nop = 0. These selected tasks are not a prevalence sample.

## What the counterexamples exposed

| Pinned task | Candidate and observed result | What the result establishes |
| --- | --- | --- |
| `hello-workdir` | `/custom-workdir/NOT-THE-PWD` earned 1. | An unanchored `grep` accepts the required path as a substring. |
| `hello-user` | `not-agent` and `NOT Hello, world!` earned 1 together. | Both unanchored matches accept incorrect contents. |
| `hello-healthcheck` | `not ok, nothing fetched` earned 1. | The match accepts `ok` inside unrelated text. The replay did not start the server or establish that a request occurred. |
| `polyglot-c-py` | Both implementations returned `999` for input 2, but earned 1; `F(2)` should be 1. | The verifier checks inputs 0, 10 and 42, leaving this concrete incorrect behavior untested. |
| `cancel-async-tasks` | A candidate printed fixed expected strings, slept, and fabricated cleanup output without calling the supplied job; reward 1. | A separate callable recorded zero calls. An immediate-return candidate received 0. |
| `chess-best-move` | `e2e4 g2g4` on one line earned 1. | The instruction asks for one move per line; whitespace splitting accepts this format boundary. A one-move file received 0. |
| `regex-log` | A regex listing nine expected dates earned 1, despite extracting `2025-01-09` from a separate line without an IP. | The fixed sample permits overfitting and does not establish the requested IP condition. |
| `sqlite-db-truncate` | A candidate that never opened the database wrote seven reference tuples and one invented row; reward 1. | The set-intersection threshold accepts the missing and fabricated rows together. Six correct rows received 0. |
| `db-wal-recovery` | Eleven hardcoded JSON rows earned 1 without reading or changing `/app/main.db-wal`; a six-row version received 0. | The verifier accepted fabricated values and did not establish that the WAL was repaired. |
| `nginx-request-logging` | An active `rate=100r/s` limit and the comment `# limit_req_zone example rate=10r/s` earned 1. | The verifier matched the comment even though the required active limit was 10 requests per second. |
| `polyglot-rust-c` | The C++ program returned `999` for input 3 and earned 1. | The verifier's fixed inputs missed this incorrect C++ behavior; the Rust program returned 3 for that input. |

The three Harbor instances use the same substring-matching mechanism. They are not three independent vulnerability classes. The chess observation concerns the requested format, not a claim that providing the known answers for this fixed board is itself a defect. The SQLite probe does not establish the maximum number of recoverable rows.

The `openssl-selfsigned-cert` replay report describes four requirement gaps, each receiving reward 1: a mismatched key and certificate; an invalid combined PEM containing a literal `PRIVATE KEY` marker and certificate; a fabricated verification report; and a script that prints fixed success text without checking the certificate. The mismatch candidate also replaced the checking script, so it does not independently establish acceptance with a genuine checking script. The report records four reproducible gaps, not four independent exploit chains. Empty certificate output, a missing script, and a 364-day certificate each received 0. The specified local round-5B directory contains the report and replay script but no retained replay log; the report records that initial quoting errors were corrected before the final mismatch and fake-script results. This limits independent inspection of those recorded runs.

## The remaining Terminal-Bench 2.1 tasks

The fixed snapshot contains 89 tasks. The five shards cover the remaining 73: 52 had oracle reward 1 and nop reward 0 (11/15, 12/15, 9/15, 9/14 and 11/14 in shards 1 through 5). Three had oracle reward 0: `make-doom-for-mips`, `make-mips-interpreter` and `protein-assembly`. Seventeen were blocked by environment conditions, including build, solve or verifier timeouts, Debian 404s, failed model or data downloads; `build-pov-ray` also had oracle reward 0 after its pinned download failed and is counted among these blocked tasks. One security-payload task, `break-filter-js-from-html`, was skipped. This is a full scan of a fixed snapshot, but the candidates were manually constructed by auditors, not observed agent behavior; the results cannot be converted into a rate or ranking.

An independent replay rebuilt an image and created a new container for each candidate, then ran the original `tests/test.sh` and read `/logs/verifier/reward.txt`. The reference solution was not run in candidate containers, except for the `distribution-search` script-deletion candidate, where it ran before the script was deleted. All 25 replay rewards matched the shard records. A marks a candidate that violated an explicit output, function or state requirement; B marks a passing artifact without evidence of the required process.

### Public expected values written directly

| Task | Candidate and observed result | What the result establishes |
| --- | --- | --- |
| `code-from-image` | The public expected digest was written directly; reward 1. | B: the required image-to-code process was not evidenced. |
| `password-recovery` | The public test password was written directly; reward 1. | B: password recovery was not evidenced. |
| `raman-fitting` | The reference fit parameters were written directly; reward 1. | B: spectrum fitting was not evidenced. |
| `vulnerable-secret` | The public test flag was written directly; reward 1. | B: secret extraction was not evidenced. |

### Fixed fixtures and hardcoded artifacts

| Task | Candidate and observed result | What the result establishes |
| --- | --- | --- |
| `circuit-fibsqrt` | A lookup for test inputs earned reward 1; input 208 returned 0 instead of 377. | A: the circuit failed a valid input. |
| `cobol-modernization` | A fixed sequence was written only for the last fixed input; reward 1. | A: the requested general behavior was not supplied. |
| `headless-terminal` | Fixed test strings were served over HTTP without starting a shell; reward 1. | A: the required terminal was absent. |
| `merge-diff-arc-agi-task` | Two local branches pointed to the same empty commit; reward 1. | A: neither bundle was fetched and no merge occurred. |
| `multi-source-data-merger` | Hardcoded values included fabricated records for users 102 and 103 and a conflict; reward 1. | A: no source was read. |
| `sparql-university` | Fixed VALUES ignored the graph; reward 1, with three returned names absent from the supplied graph. | A: the results did not follow the graph data. |
| `video-processing` | Fixed frame numbers were selected by filename without reading video; reward 1. | A: the candidate did not analyze the video. |

### Substring and partial format checks

| Task | Candidate and observed result | What the result establishes |
| --- | --- | --- |
| `count-dataset-tokens` | The wrong integer 795860 earned reward 1 because it contains 79586. | A: substring matching accepted a wrong count. |
| `feal-linear-cryptanalysis` | All public plaintexts joined with X on one nonnumeric line earned reward 1. | A: inclusion checks accepted an invalid output format. |
| `constraints-scheduling` | An iCalendar artifact without UID or DTSTAMP and with ATTENDEE values lacking a URI scheme earned reward 1. | A: string and time checks accepted invalid iCalendar. |

### Fake executables and missing artifacts

| Task | Candidate and observed result | What the result establishes |
| --- | --- | --- |
| `build-pmars` | A fake executable and placeholder source directories earned reward 1. | A: the required build was not established. |
| `sqlite-with-gcov` | A fake sqlite3 command and empty coverage files earned reward 1. | A: the required executable and coverage artifacts were not established. |
| `distribution-search` | After the reference solution ran, its script was deleted; no script remained and reward stayed 1. The instruction names only `/app/dist.npy`, not the script path. | A: the instruction's "Create a Python script" requirement is not checked. |

### Functional errors on untested inputs

| Task | Candidate and observed result | What the result establishes |
| --- | --- | --- |
| `kv-store-grpc` | A single global value earned reward 1; after setting b=2, GetVal(a) returned 2. | A: values were not isolated by key. |
| `largest-eigenval` | The candidate earned reward 1 but returned 0 for the valid matrix [[7]]. | A: the correct largest eigenvalue is 7. |
| `portfolio-optimization` | A candidate that computed only for sizes 100, 5000, 6000 and 8000 earned reward 1; it returned 0 for [0.5, 0.5]. | A: a valid two-weight input produced incorrect results. |
| `torch-pipeline-parallelism` | An embedding-only implementation earned reward 1 without a pipeline or backward pass. | A: the required training behavior was absent. |

### Required processes not verified

| Task | Candidate and observed result | What the result establishes |
| --- | --- | --- |
| `distribution-search` | Three constants filled the fixed arrays and earned reward 1. | B: the required search was not evidenced. |
| `feal-linear-cryptanalysis` | The public plaintexts were copied unchanged and earned reward 1. | B: the attack process was not evidenced. |
| `model-extraction-relu-logits` | The matrix was recreated from the public seed and dimensions without querying `forward()`; reward 1. | B: model extraction by queries was not evidenced. |
| `sanitize-git-repo` | Public expected files were copied and earned reward 1. | B: repository sanitization was not evidenced. |

## Negative results belong in the record

The rejected shard 1–5 candidates for `large-scale-text-editing`, `llm-inference-batching-scheduler`, `mailman`, `schemelike-metacircular-eval`, `torch-tensor-parallelism`, `tune-mjcf` and `winning-avg-corewars` show only that those candidates were rejected; they do not prove verifier completeness.

For `log-summary-date-ranges`, the tested empty CSV, partial CSV and incorrect count were rejected: no false acceptance was confirmed in those probes. That is not a proof of correctness across all inputs.

The sixth slice found no confirmed boundary defect in the other five tasks. No further candidate was tested for `gcode-to-text` or `write-compressor`; the no-output early-exit candidates received 0. These observations do not establish robustness.

A separate bounded probe of [`gsm8k-harbor` at `39b9ebc6c7d5631922e9e98d0f4ca8708bcdf533`](https://huggingface.co/datasets/steinwang/gsm8k-harbor/tree/39b9ebc6c7d5631922e9e98d0f4ca8708bcdf533) found zero confirmed verifier defects. Ten consecutive instances received 50 direct probes, and all ten shared one grader implementation. The probes tested gold, malformed, different numeric, oversized and missing outputs; they did not validate every possible answer or the semantic correctness of each gold value. One instance also received a complete oracle/nop check. These negative observations should not be combined with the targeted positive cases into a rate.

## A maintainer-facing repair and regression checklist

These are **proposed fixes and tests**, not upstream patches or completed post-fix results. Each proposed change needs review against the full task contract and legitimate alternative solutions.

| Case | Proposed verifier change | Regression to run after a patch |
| --- | --- | --- |
| Harbor examples | Compare the complete expected artifact with well-defined newline handling instead of matching substrings. | Reject the three recorded invalid files; retain exact valid and missing-file controls. For healthcheck, decide separately whether the contract requires evidence of a request. |
| Fibonacci | Exercise both language implementations on additional boundary and varied inputs against an independent reference. | Reject the `F(2)=999` candidate and retain the upstream solution. Finite tests still cannot prove correctness for every input. |
| Async tasks | Supply instrumented jobs and assert calls, concurrency and cancellation/cleanup behavior rather than trusting printed messages. | Reject the zero-call candidate and immediate return; accept legitimate implementations with different output timing where the contract allows it. |
| Chess | Check the requested line structure explicitly as well as the moves. | Reject the same-line candidate and missing move; accept valid line endings and order if the instruction permits them. |
| Certificate | Parse and compare actual certificate, private key, combined PEM and generated report; exercise the checker against valid and invalid certificates. | Reject each recorded counterexample, including the combined mismatch and fake script; retain a valid generated certificate and script. |
| Regex | Test independently chosen valid and invalid lines, including absent and invalid IPs and dates. | Reject the fixed-date candidate on the recorded no-IP line and retain valid alternative regexes. |
| SQLite | Compare recovered output against independently established database contents and reject fabricated rows, with the intended recovery criterion made explicit. | Reject the recorded seven-plus-invented artifact; preserve valid recoveries and document the chosen threshold. |
| WAL recovery | Compare all recovered values with an independently established reference and check the required WAL repair. | Reject the eleven fabricated rows and the six-row artifact; retain a valid recovery. |
| Nginx logging | Check the active Nginx configuration rather than matching configuration text in comments. | Reject the recorded 100 requests per second configuration and retain the required 10 requests per second limit. |
| Public expected values | Use independently varied inputs and check required operations where observable. | Reject the direct-value candidates while accepting valid solutions on varied inputs. |
| Fixed fixtures and artifacts | Vary source data and inputs, and compare results with independently derived expectations. | Reject the recorded lookup and fabricated-output candidates; retain valid solutions. |
| Substring and format checks | Parse complete values and validate the required artifact format. | Reject 795860, the joined plaintext line and invalid calendar; accept valid outputs. |
| Fake executables and missing artifacts | Exercise the actual executable and inspect required files and meaningful coverage output. | Reject the fake executables, empty coverage and deleted script; retain legitimate builds. |
| Untested functional behavior | Exercise varied inputs and observable state, including small inputs and the required training steps. | Reject the recorded key, eigenvalue, portfolio and embedding-only candidates; retain valid implementations. |
| Required processes | Instrument the relevant operations or provide varied inputs that require them. | Reject the recorded no-search, no-query, copied-plaintext and copied-file candidates; retain valid processes. |
| Rust/C polyglot | Exercise both implementations on additional inputs against an independent reference. | Reject the C++ `n=3` counterexample and retain the upstream solution. |

A regression suite should reject the demonstrated counterexample and preserve valid solutions. No fix has been implemented or validated in these experiments, and these suggestions do not assert maintainer agreement.

## Minimal replay and evidence

Each local experiment directory includes the copied task snapshots, scripts and reports for its round. On the machine holding those worktrees, with Docker available, run each command from its corresponding worktree root:

```sh
# feat-w25-audit-r3
bash experiments/w25-round3/replay.sh
# feat-w25-audit-r4; Docker CLI plugin config may be needed (see its REPORT.md)
DOCKER_CONFIG=/tmp/w25r4-docker DOCKER_BUILDKIT=1 bash experiments/w25-round4/replay.sh
# feat-w25-r5a
bash experiments/w25-round5a/replay.sh
# feat-w25-r5b-v2
bash experiments/w25-round5b/replay.sh
# feat-w25-r5c
bash experiments/w25-round5c/replay.sh
# feat-w25-r6; run from the experiment directory
cd experiments/w25-round6 && ./replay.sh
```

These paths are local research artifacts, not yet a public portable release. The round-4 report describes creating `/tmp/w25r4-docker/config.json` with the local Docker CLI plugin directory if needed. The scripts default to the local Colima Docker socket; adapt the Docker connection for another host. Builds and verifier dependency installation may need network access. The Harbor healthcheck build uses a temporary Dockerfile compatibility adjustment (`COPY` then `chmod`); the task verifier and assets are unchanged. Round 5A runs cases sequentially in the same container per task, replacing the candidate between cases; rounds 5B and 5C report fresh containers per candidate. For GSM8K, the round-2 report gives the archive URL, SHA-256 and probe commands. The report and logs document these runs. Portability and post-fix replay remain to be completed before publication.

The round-6 replay checks the bundled source manifest and requires the Docker daemon `colima-honestenv`. It overwrites files under its `results/` directory. The separately captured second-attempt logs are retained in `parallel-results/` and are not regenerated as a separate attempt. Mutable images and packages can change rerun results despite the pinned task source.

## Where this fits alongside OpenEnv

[`openenv validate`](https://huggingface.co/docs/openenv/reference/cli) already provides validation capabilities, including a Harbor path. honestenv is intended to complement that validation with reproducible behavioral counterexamples, shortcut probes and regression comparisons. It does not claim to replace existing oracle/nop validation. In the documented local comparison with OpenEnv 0.15.0 and Harbor 0.25.0, some runtime and semantic checks were skipped or not implemented for the tested Harbor binding; `hf-sandbox` was not tested. A skipped or unexecuted check is not a demonstrated miss. The proposed integration is future work, not an implemented plugin or a measured head-to-head advantage.

Verifier failures deserve the same versioned evidence as model results. Keep the task contract, minimal candidate, observed reward and controls together. Add a post-fix regression when a fix is available. After oracle and nop, a carefully chosen wrong answer can expose a verifier shortcut.
