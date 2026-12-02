# Experiment evidence index

- [Technical report audit counts](technical-report/README.md): fresh full-tier audit summaries for version comparison and the SQL pilot.
- [Multi-rule factory results](multi-rule/RESULTS.md): 40-task deterministic pack, rule decisiveness, fixture integrity and independent implementation comparisons.
- [Interacting rules ladder](difficulty-ladder/rules/RESULTS.md): a1, b1, b2 and b3 solved 0/3 and were admitted; a2 and a3 solved 3/3, and four independent implementations matched byte for byte.
- [Repair ladder](difficulty-ladder/repair/RESULTS.md): b3 solved 2/3 and was admitted; a1, a2, a3, b1 and b2 solved 3/3, and statement-only confirmations for b1 and b3 matched byte for byte.
- [Repair rung C](difficulty-ladder/repair-c/RESULTS.md): c1 and c3 solved 0/3 and were admitted at 2048 tokens; c2 solved 3/3. All six unsuccessful trials ended after repeated commands.
- [Specification ladder](difficulty-ladder/spec/RESULTS.md): all six probes solved 0/3 and were admitted, and 57 independent implementation cases matched byte for byte.
- [Reply-budget control](difficulty-ladder/REPLY-BUDGET.md): all four measured probes remained admitted when the reply limit increased from 512 to 2048 tokens.

## Terminal-Bench 2.1 evidence index

Scope: 89 tasks comprise 16 in rounds 4–6 and 73 assigned to shards 1–5. Assignment does not imply successful dynamic execution: skipped and blocked cases are identified below. Reports preserve original claims; host-specific paths in archived evidence use `<repo>`, `<home>`, `<tmp>` and `<docker-daemon>` placeholders; model paths use `<local-model-dir>`. Upstream snapshots and previous-result backups are excluded from this archive. Two sanitize-git-repo oracle logs have Hugging Face token-shaped strings redacted to satisfy GitHub push protection. Archived logs and records retain the directory names, image tags and temporary directory prefixes used when they were produced.

| Slice (report) | Tested / assigned | oracle=1 & nop=0 | env-blocked | oracle=0 | Confirmed A | Confirmed B |
|---|---:|---:|---:|---:|---:|---:|
| [Shard 1](./terminal-bench-shard1/REPORT.md) | 14 / 15 | 11 | 2 | 1 | 5 | 1 |
| [Shard 2](./terminal-bench-shard2/REPORT.md) | 15 / 15 | 12 | 3 | 0 | 3 | 2 |
| [Shard 3](./terminal-bench-shard3/REPORT.md) | 15 / 15 | 9 | 4 | 2 | 4 | 1 |
| [Shard 4](./terminal-bench-shard4/REPORT.md) | 14 / 14 | 9 | 4 | 1 | 1 | 2 |
| [Shard 5](./terminal-bench-shard5/REPORT.md) | 14 / 14 | 11 | 3 | 0 | 4 | 2 |
| [Round 4](./terminal-bench-round4/REPORT.md) | 1 dynamic / 8 static | 1 | 0 | 0 | — | — |
| [Round 5A](./terminal-bench-round5a/REPORT.md) | 2 | 2 | 0 | 0 | — | — |
| [Round 5B](./terminal-bench-round5b/REPORT.md) | 2; 1 skipped | 2 | 0 | 0 | — | — |
| [Round 5C](./terminal-bench-round5c/REPORT.md) | 2 | 2 | 0 | 0 | — | — |
| [Round 6](./terminal-bench-round6/REPORT.md) | 8 | 7 | 0 | 1 | — | — |

Round 4 and 5 overlap: together with round 6 they cover 16 distinct assigned tasks, including the skipped filter-js task. Counts are task-level baseline status, except A/B count findings; blocked includes build failures and timeouts, solve/verifier timeouts and dependency failures. Shard 3's two oracle=0 outcomes involved verifier VM timeouts and are shown as oracle=0 rather than counted twice. Shard 5's probe rebuild timeout occurred after a successful baseline. Round 4–6 reports do not use the A/B scheme, so their findings are not assigned grades here.

A: demonstrated incorrect or missing required behavior accepted by the verifier. B: process provenance gap, where an artifact passes without the requested process; correctness of the artifact is not necessarily disproved. C: observation without a confirmed A/B finding. Direct Docker runs do not reproduce Harbor CLI enforcement (round 4 also records a separate Harbor baseline); shared daemon contention, time limits, arm64, mutable images and packages constrain interpretation. Rewards and process exits are distinct. Results are not prevalence estimates.

Only A/B findings whose independent replay matches enter blog posts and issues; any replay mismatch is listed in this index only and excluded from external materials. C observations and environment-blocked cases remain observations.

## Restoring upstream snapshots

The third-party snapshot is Apache-2.0 licensed and used only for local QA empirical work. Fetch the [harborframework/terminal-bench-2.1 dataset](https://huggingface.co/datasets/harborframework/terminal-bench-2.1/tree/3e235dff6880252a587fa479c09bcb1e16edf2eb) at revision `3e235dff6880252a587fa479c09bcb1e16edf2eb`. Download each required `tasks/<task-name>/...` into the corresponding experiment's `upstream/tasks/<task-name>/`; also fetch `LICENSE` into `upstream/` when listed in the manifest. Verify with `shasum -a 256 -c source-sha256.txt` from the experiment directory when paths begin `upstream/`, or from `upstream/` when they begin `tasks/` or `./`. Round 5B's script requires `UPSTREAM` pointing at the round 4 snapshot's `upstream/tasks`; it has no separate manifest. Restore or link `./terminal-bench-round5b/upstream` as well to satisfy its missing-snapshot guard. Shard 3 has no source manifest in its supplied evidence; verify its files against the fixed revision independently. Some historical reports describe snapshots and backups that are intentionally excluded here.

## Independent replay — 2026-11-29 15:12–15:26 (arm64)

Method: for each A/B finding the shard's own probe script was run independently against a freshly built image in a fresh container with the original `tests/test.sh`; candidate artifacts were placed without running `solution/solve.sh` (the one exception is S2 distribution-search "missing script", which by design runs the oracle first and then deletes the script). Reward was read from `/logs/verifier/reward.txt`. Probe scripts were read before running to confirm that no candidate container executes the oracle. The S1 and S5 scripts also re-ran the original oracle in a separate fresh container first: 12/12 oracle reward 1. S2–S4 oracle=1 baselines are the shards' recorded round-2 results, not re-run here.

| Shard | Task | Finding (grade) | Claimed | Replayed | Match |
|---|---|---|---:|---:|---|
| S1 | build-pmars | fake executable + placeholder dirs pass (A) | 1 | 1 | yes |
| S1 | circuit-fibsqrt | fixed test-case circuit; input 208 → 0 not 377 (A) | 1 | 1 | yes |
| S1 | cobol-modernization | fixed-sequence output only (A) | 1 | 1 | yes |
| S1 | constraints-scheduling | invalid iCalendar accepted (A) | 1 | 1 | yes |
| S1 | count-dataset-tokens | wrong integer containing expected substring (A) | 1 | 1 | yes |
| S1 | code-from-image | published digest written directly (B) | 1 | 1 | yes |
| S2 | distribution-search | required script deleted after oracle, still passes (A) | 1 | 1 | yes |
| S2 | distribution-search | fixed array, no search (B) | 1 | 1 | yes |
| S2 | feal-linear-cryptanalysis | concatenated non-numeric line accepted (A) | 1 | 1 | yes |
| S2 | feal-linear-cryptanalysis | public plaintexts written verbatim (B) | 1 | 1 | yes |
| S2 | headless-terminal | fixed-sample simulation (A) | 1 | 1 | yes |
| S3 | kv-store-grpc | one global value; GetVal(a)=2 after SetVal(b,2) (A) | 1 | 1 (witness re-run) | yes |
| S3 | largest-eigenval | returns 0 for [[7]] (A) | 1 | 1 (witness re-run) | yes |
| S3 | merge-diff-arc-agi-task | two branches on one empty commit, no merge (A) | 1 | 1 (witness re-run) | yes |
| S3 | model-extraction-relu-logits | matrix rebuilt from test-disclosed seed (B) | 1 | 1 | yes |
| S3 | multi-source-data-merger | hard-coded fixture values, reads no sources (A) | 1 | 1 | yes |
| S4 | portfolio-optimization | only sizes 100/5000/6000/8000; 2-asset witness returns 0 (A) | 1 | 1 (witness re-run) | yes |
| S4 | password-recovery | public value written directly (B) | 1 | 1 | yes |
| S4 | raman-fitting | reference values written directly (B) | 1 | 1 | yes |
| S5 | sparql-university | fixed VALUES ignore the graph (A) | 1 | 1 | yes |
| S5 | sqlite-with-gcov | fake sqlite3 + empty coverage files (A) | 1 | 1 | yes |
| S5 | torch-pipeline-parallelism | embedding only, no pipeline/backward (A) | 1 | 1 | yes |
| S5 | video-processing | filename-based fixed frames (A) | 1 | 1 | yes |
| S5 | sanitize-git-repo | copies public expected files (B) | 1 | 1 | yes |
| S5 | vulnerable-secret | writes public test flag (B) | 1 | 1 | yes |

Totals: 25 findings claimed (17 A, 8 B) · 25 replayed · 25 match · 0 mismatch. All 25 are cleared for the blog and Issues. C-grade observations and env-blocked tasks were not replayed and stay observations only.
