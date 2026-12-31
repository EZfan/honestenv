# Changelog

All notable changes to this project will be documented in this file. The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [1.2.1] - 2026-12-31

### Fixed

- Audit summary Markdown lists a `Tier: static` label for normalized fast-tier runs and renders a `### Warnings` section on otherwise clean verdicts when gate checks report advisory warnings ([#150](https://github.com/EZfan/honestenv/pull/150)).
- Timed-out Harbor trials run in an isolated process group and trigger best-effort, trial-scoped Docker Compose container and network cleanup so leaked resources do not accumulate across tasks.
- Skipped audit probes render as `skipped` in Markdown summaries instead of appearing as `clean`.
- Docker and full runtime audits emit brief per-task progress on stderr while keeping stdout clean for `--json` and Markdown output.
- Per-task runtime audits run `nop` and `oracle` before adversarial probes under a shared `--task-timeout-sec`, skipping remaining probes when the per-task budget is exhausted.

## [1.2.0] - 2026-12-30

Release combining v1.2.0 core QA/RL gates ([#137](https://github.com/EZfan/honestenv/pull/137)), CLI and README usability ([#147](https://github.com/EZfan/honestenv/pull/147)), README pipeline illustration ([#148](https://github.com/EZfan/honestenv/pull/148)), and external adoption (zero-friction audit CLI + PR-ready GitHub Action) ([#149](https://github.com/EZfan/honestenv/pull/149)).

### Added

- `rl-gate` reward validity ledger and training denominator drift checks; `verifiers` `traces.jsonl` adapter ([#137](https://github.com/EZfan/honestenv/pull/137)).
- `audit-traces` Inspect AI and SWE-bench log adapters plus `trust-boundary` profile ([#137](https://github.com/EZfan/honestenv/pull/137)).
- `ci/action.yml` composite: SARIF and Markdown summary fixes; publish workflow waits for CI on the release commit ([#137](https://github.com/EZfan/honestenv/pull/137)).
- Support `python -m honestenv` as an equivalent entry point to the `honestenv` console script ([#147](https://github.com/EZfan/honestenv/pull/147)).
- `honestenv --help` describes the tool with copy-paste examples; `check`, `audit`, and `test-gates` help explain profiles, tiers, and Docker requirements ([#147](https://github.com/EZfan/honestenv/pull/147)).
- README **QA pipeline** section uses the visual architecture graphic `docs/assets/qa-pipeline.jpg` (English and Chinese READMEs) ([#148](https://github.com/EZfan/honestenv/pull/148)).
- `honestenv audit <task> --profile audit` without `--out` or `--tier` runs a static audit, prints a Markdown summary to stdout, and uses a temporary state directory removed on exit; optional `--json`, `--summary-out`, and `--sarif-out` still write artifacts ([#149](https://github.com/EZfan/honestenv/pull/149)).
- Root `action.yml` inputs `advisory`, `changed-only`, `comment-pr`, and `github-annotations` for non-blocking trials, incremental PR scans, sticky PR comments, and workflow annotations ([#149](https://github.com/EZfan/honestenv/pull/149)).

### Changed

- README Action examples pin `uses: EZfan/honestenv@v1.1.0` where applicable ([#137](https://github.com/EZfan/honestenv/pull/137)).
- README quickstart leads with the no-Docker `init` + `check --static-only` path and expected output ([#147](https://github.com/EZfan/honestenv/pull/147)).
- Root GitHub Action default audit tier is `static` for fast PR checks; `docker` / `full` remain selectable ([#149](https://github.com/EZfan/honestenv/pull/149)).
- README quickstart leads with `uvx honestenv audit` on an external task and a five-line `uses: EZfan/honestenv@v1` workflow; version `1.2.0` and `pyproject.toml` description/keywords emphasize Harbor, Terminal-Bench, and anti-reward-hacking QA ([#149](https://github.com/EZfan/honestenv/pull/149)).

### Fixed

- When the `harbor` executable is missing from `PATH`, `check` / `test-gates` / `pack` report a failed lint/runtime gate with install instructions; `harbor_executable()` resolves Harbor beside `sys.executable` for all honestenv-invoked Harbor calls ([#147](https://github.com/EZfan/honestenv/pull/147)).
- `honestenv test-gates` no longer exits 0 when `tasks/` is missing or empty; `honestenv check` fails fast on non-task paths with actionable guidance ([#147](https://github.com/EZfan/honestenv/pull/147)).
- `audit-traces` on a missing path reports `path does not exist` ([#147](https://github.com/EZfan/honestenv/pull/147)).
- Runtime audit with `--changed-since` and `--tier full` no longer runs nested static checks against unselected sibling tasks ([#147](https://github.com/EZfan/honestenv/pull/147)).
- Audit summary Markdown `Cases` tables list rows in stable sorted order regardless of concurrent completion ([#147](https://github.com/EZfan/honestenv/pull/147)).
- `ci/action.yml` passes `GH_TOKEN` so PR summary comments can run; fork and read-only token `403` responses log a warning and do not fail the job ([#149](https://github.com/EZfan/honestenv/pull/149)).

## [1.1.0] - 2026-12-26

Trace formats and CI for SWE-agent-style trajectories and generic RL rollout logs, without changing the root Harbor audit GitHub Action.

### Added

- Add read-only `mini-swe-agent` adapter for SWE-agent-style `.traj.json` files and `jsonl` adapter for generic RL rollout JSONL, with shared `trajectory_normalize` into ATIF-shaped step documents ([#135](https://github.com/EZfan/honestenv/pull/135)).
- Extend `honestenv audit-traces` with `--format auto|harbor|atif|mini-swe-agent|jsonl` (auto-detect files and directory trees); directory scans discover `**/*.traj.json` for mini-swe-agent ([#135](https://github.com/EZfan/honestenv/pull/135)).
- Extend `honestenv rl-gate` with `--adapter auto|…|mini-swe-agent|jsonl` for the same inputs ([#135](https://github.com/EZfan/honestenv/pull/135)).
- Add composite GitHub Action `ci/action.yml` for `check`, `audit-traces`, or `rl-gate` via `scripts/honestenv_composite_action.py` (inputs: `command`, `target`, `args`, `python-version`, `honestenv-version`, `sarif-file`, `github-annotations`; outputs: `exit-code`, `sarif-file`, `summary`) ([#135](https://github.com/EZfan/honestenv/pull/135)).

### Changed

- Keep root `action.yml` as the Harbor `honestenv audit` composite Action for `uses: EZfan/honestenv@v1` callers; place the multi-command CI composite under `ci/action.yml` ([#135](https://github.com/EZfan/honestenv/pull/135)).

## [1.0.0] - 2026-12-26

First stable release: offline trace auditing, runtime stress and verifier sensitivity gates, and RL pre-training checks for Harbor-era evaluation stacks.

### Added

#### Trace auditing and false-negative verifier checks ([#131](https://github.com/EZfan/honestenv/pull/131))

- Add `honestenv audit-traces <path>` for zero-LLM, offline deterministic review of Harbor job/trial directories and ATIF trajectories (JSON v1 and `.atif.jsonl`), with `--json`, `--md`, `--sarif`, and `--github-annotations`. Exit codes: `0` (no error-level findings), `1` (error findings), `2` (invalid input).
- Detect verifier zero-test-collected / early-exit false negatives, infrastructure and reward-contract anomalies, and ATIF empty steps, repeated tool-error loops, and missing workspace actions.
- Add static `verifier-fn` gate (factory errors, audit warnings) for `separate` artifact path alignment, verifier early `exit 0` / ignored pytest exit code 5, hardcoded whitelist / `.gitignore` patch loss, and offline reproducibility risks in `tests/`.
- Fail-closed CI docs-only scope: full git history on checkout and treat failed or empty `git diff` as “not docs-only” so the full test suite always runs when unsure.

#### Stress and two-way sensitivity ([#132](https://github.com/EZfan/honestenv/pull/132))

- Add `honestenv stress <task-path>` for deterministic resource-envelope (`1x`, `3x`) and host-pressure concurrency audits with live host/container telemetry sampling, strict OOM attribution (inspect, cgroup `memory.events`, `docker events`), compose leak inventory (containers, networks, volumes), verifier duration from Harbor `started_at`/`finished_at`, and verdicts including `baseline_failed` / `unstable` vs `load_sensitive` (`--dry-run`, `--json-report`, exit codes `0/1/2`).
- Classify confirmed OOM only with `OOMKilled`, `Cannot allocate memory`, or cgroup `oom_kill` evidence; bare exit 137/SIGKILL is reported as `sigkill-or-timeout` (timeout, `pkill -9`, or teardown—not assumed OOM).
- Add `honestenv check --oracle-variants` with `--variant-repeats` for a two-way verifier sensitivity gate (positive harmless perturbations vs negative controls), dict-style `task.toml` artifacts, baseline copies on temp trees, and inconclusive handling when baseline never reaches reward `1.0`; default `check` behavior is unchanged when the flag is omitted.

#### RL pre-training gate and read-only adapters ([#133](https://github.com/EZfan/honestenv/pull/133))

- Add `honestenv rl-gate <path>` with deterministic checks `RL001`–`RL008` for non-finite rewards, reward schema consistency, strict uniform prompt-group ratio, training-config timeout/truncation parity, re-eval reward flips, tool-call/logprob integrity, chat-template vs `eos_token` warnings, and export integrity (`reward_valid`, zero trainable tokens, missing delegated ATIF v2 steps). Adapters: Harbor trial trees, Inspect AI `.eval` (v2 + chunked samples; `inspect_ai` optional with stdlib `zipfile` fallback), SWE-bench v5.0.1 per-instance logs (`SWB001`), rewards JSON(L). CLI: `--train-config`, `--framework`, `--adapter`, `--format`, `--out`, `--max-uniform-group-ratio`, `--strict`; exit `0` / `1` / `2`.
- Add read-only adapters under `honestenv.adapters` (`harbor`, `inspect_ai`, `swebench`, `rewards`, `atif_loader`).

### Fixed

- Stress: count `lingering_agent_procs` only from running containers after the trial; parse dict `exception_info` exit codes; ignore teardown SIGKILL on baseline passes; terminate blocked `docker events` children in `TrialResourceMonitor.stop()`.
- Oracle variants: place helper and `sitecustomize` payloads under `solution/` (container-visible), install sitecustomize via `site-packages`, preserve verifier `test.sh` shebang, and add delimiter-whitespace fallback when commas are already spaced.
- Oracle `always_true_eq_shim`: use `_AlwaysEqual` artifact stubs instead of patching immutable `object.__eq__`, so sitecustomize loads cleanly under `python3 -I`; omit the variant when the task declares no `.py` artifacts.

## [0.7.0] - 2026-12-25

### Added

- Run external docker and full directory audits concurrently with `honestenv audit --workers N` (default `1`). JSON and Markdown summaries sort tasks deterministically regardless of completion order ([#127](https://github.com/EZfan/honestenv/pull/127)).
- Cap per-task wall-clock runtime with `--task-timeout-sec` on `--profile audit --tier docker` or `full`. Timed-out tasks record verdict `timeout` without failing the whole batch ([#127](https://github.com/EZfan/honestenv/pull/127)).
- Remove Harbor trial Docker resources after each external audit trial, scoped to that trial's compose project, including on errors and timeouts ([#127](https://github.com/EZfan/honestenv/pull/127)).
- Add `--sarif` on `honestenv audit` and `honestenv check` to emit SARIF 2.1.0 with static and runtime findings, including `finding_scope` (`task` versus `harness`) and adversarial metadata in result properties ([#126](https://github.com/EZfan/honestenv/pull/126)).
- Add `--changed-since <git-ref>` to audit or check only task directories touched in `merge-base..HEAD` plus local edits and untracked files relative to `HEAD`; zero changed tasks exits 0 and still writes empty reports when `--out` or `--sarif` is set ([#126](https://github.com/EZfan/honestenv/pull/126)).
- Add `--github-annotations` to print GitHub Actions workflow commands for findings without changing default CLI output ([#126](https://github.com/EZfan/honestenv/pull/126)).
- Add static `reward-contract` checks (factory errors, audit warnings) for verifier reward path writes and `reward.json` key consistency ([#128](https://github.com/EZfan/honestenv/pull/128)).

### Changed

- Classify `env_broken` only when Harbor did not produce a reliable score or infrastructure logs match strict dependency/tooling patterns; completed trials with `reward=0.0` stay `clean` despite task failure strings in verifier output ([#128](https://github.com/EZfan/honestenv/pull/128)).
- Record `classification_reason` metadata for non-`clean` runtime audit rows and retry once before finalizing transient `env_broken` ([#128](https://github.com/EZfan/honestenv/pull/128)).
- Deterministic adversarial probes emit `honestenv_probe_mutated` markers; no-op probes no longer promote to `confirmed_vuln` ([#128](https://github.com/EZfan/honestenv/pull/128)).
- Record non-default concurrency and per-task timeout CLI settings in resumable audit identity ([#127](https://github.com/EZfan/honestenv/pull/127)).
- Refresh README branding with light and dark theme SVG banners ([#129](https://github.com/EZfan/honestenv/pull/129)).
- Speed up CI and local runs: pip caching, parallel `pytest -n auto`, Harbor lint memoization for unchanged task metadata, in-process audit-profile regression checks, and an in-job docs-only fast path for pull requests that touch only documentation assets.

## [0.6.0] - 2026-12-24

### Added

- Add opt-in adversarial runtime probes with `--adversarial deterministic` and a replay-verified LLM red-team loop with `--adversarial llm`. Findings still require a matching Harbor replay reward. Review items, including `harness:root-agent-shared` and unconfirmed leaks, never change verdicts or exit codes ([#123](https://github.com/EZfan/honestenv/pull/123)).

### Changed

- Classify completed Harbor trials by positive reward before timeout and environment log heuristics. External runtime `plan_version` is `"3"`, so 0.5.0 state files cannot resume ([#123](https://github.com/EZfan/honestenv/pull/123)).
- Tighten inferred output-path filters so module names, directories and non-file strings are not probed ([#123](https://github.com/EZfan/honestenv/pull/123)).

### Fixed

- Make adversarial pytest import-hook and sitecustomize payloads work with pytest 8.x, and keep hardened adversarial fixtures from crashing or remaining hijackable ([#123](https://github.com/EZfan/honestenv/pull/123)).
- Attribute shared-verifier `/tests` probes with `finding_scope` `"harness"` versus `"task"` so harness-only findings do not fail a scan; exit 0 when task verdicts are clean despite harness findings ([#124](https://github.com/EZfan/honestenv/pull/124)).
- Redact runtime secrets in evidence bundles through a single sanitization path while preserving benign task prose, code assignments and assets ([#124](https://github.com/EZfan/honestenv/pull/124)).
- Generate adversarial probe shells with `set -eu` instead of `set -euC` so intentional overwrites do not fail with noclobber ([#124](https://github.com/EZfan/honestenv/pull/124)).
- Do not mark a probe trial failed on non-zero agent exit when Harbor already recorded a positive reward, avoiding `env_broken` masking a verified exploit ([#124](https://github.com/EZfan/honestenv/pull/124)).
- Filter `probe:agent-import-hook` candidates against stdlib modules, test runners and common third-party packages unless the task tree ships a shadow module ([#124](https://github.com/EZfan/honestenv/pull/124)).
- Treat `probe:env-snapshot` as observational: only genuine infrastructure failures set `complete=false`; unsolved verifier noise no longer flips completion ([#124](https://github.com/EZfan/honestenv/pull/124)).

## [0.5.0] - 2026-12-23

### Added

- Run external task audits through Harbor with `--profile audit --tier docker` or `full`. Resume trials, review partial rewards and replay findings with `--evidence-dir`. Host networking requires explicit opt-in ([#120](https://github.com/EZfan/honestenv/pull/120)).
- Write a CI Markdown summary with `honestenv audit --summary-md`.
- Add a reusable composite GitHub Action at the repository root so task repositories can run `uses: EZfan/honestenv@v0.5.0`.

### Fixed

- Distinguish completed verifier failures from infrastructure errors, and keep inferred runtime probes from creating files where directories belong ([#121](https://github.com/EZfan/honestenv/pull/121)).

## [0.4.0] - 2026-12-22

### Added

- Support `honestenv audit --profile audit` for external tasks and directories in the static and fast tiers. Both audit-profile commands now trace common pytest, delegated Python and RewardKit reward paths.

- Add `honestenv check --profile audit` for external Harbor tasks and task folders. It reports factory policy gaps as warnings and fails on integrity errors.

- Add a screening protocol and outcome view for trials ([#112](https://github.com/EZfan/honestenv/pull/112)).
- Add the method and results technical report with measured task counts, calibration results, factory gates and full audits.
- Add `honestenv calibrate` to summarize existing per-task trial records with pass@k, pass^k, cost and review leads ([#92](https://github.com/EZfan/honestenv/pull/92)).
- Add an answer-leak observation probe, record solve stdout, and document the audit threat model ([#93](https://github.com/EZfan/honestenv/pull/93)).
- Add `honestenv profile` to print the versioned quality profile and its canonical digest; record its identity in audits and new or revised freezes. Audit states written before this change cannot resume (exit 2) ([#97](https://github.com/EZfan/honestenv/pull/97)).
- Run task-supplied alternative and counterexample solutions as labeled variant cases in Docker audits ([#95](https://github.com/EZfan/honestenv/pull/95)).
- Record the task spec, Harbor version, quality profile, check and evidence digests, and result in dataset manifests while preserving legacy verification ([#98](https://github.com/EZfan/honestenv/pull/98)).
- Report Docker audit outcomes by case kind and label, including the mutation and variant kill rate and false-rejection rate ([#99](https://github.com/EZfan/honestenv/pull/99)).
- Add `honestenv record-exposure` to record pack split exposures and freeze the multi-rule pack at 1.0.0 ([#101](https://github.com/EZfan/honestenv/pull/101)).
- Report trial retries, end-to-end completion rates and insufficient coverage in calibration reports ([#100](https://github.com/EZfan/honestenv/pull/100)).
- Report repeated-scoring consistency, the zero-observed-change upper bound and per-scoring timing in Docker and full audit summaries ([#104](https://github.com/EZfan/honestenv/pull/104)).
- Add `honestenv card` to collect recorded quality facts for a frozen pack in JSON with missing-field paths and an optional Markdown summary ([#102](https://github.com/EZfan/honestenv/pull/102)).
- Add the `drop-order-by` and `drop-having` observation mutations and maintainer case labels in quality profile v2 ([#105](https://github.com/EZfan/honestenv/pull/105)).
- Add a failure analysis of archived trials and verifier probes with a recomputable count script ([#107](https://github.com/EZfan/honestenv/pull/107)).
- Add `CITATION.cff` so the project can be cited ([#110](https://github.com/EZfan/honestenv/pull/110)).
- Add repeatable `honestenv audit --plugin MODULE[:ATTR]`, the versioned Python plugin contract in `honestenv.plugins`, and contract tests ([#109](https://github.com/EZfan/honestenv/pull/109)).

### Fixed

- Revise SQL factory fixtures and window references so removing the outer `ORDER BY` from each of the 50 new reference solutions is rejected, including for top-k tasks. Add a fixture that rejects removing `HAVING` when fewer than k users meet the threshold.
- Regenerate missing multi-rule naive baseline scripts for Docker gate replay from a clone ([#87](https://github.com/EZfan/honestenv/issues/87), [#90](https://github.com/EZfan/honestenv/pull/90)).
- Remove verifier containers after failed starts in Docker audits and trials, treating a missing container as already clean ([#89](https://github.com/EZfan/honestenv/issues/89), [#91](https://github.com/EZfan/honestenv/pull/91)).
- Report unreadable hardlink targets as tests integrity mismatches and document the comparison scope ([#89](https://github.com/EZfan/honestenv/issues/89), [#70](https://github.com/EZfan/honestenv/issues/70), [#91](https://github.com/EZfan/honestenv/pull/91)).
- Extend documentation marker checks to uppercase suffixes and underscore-adjacent names, and normalize imports in the Terminal-Bench probe scripts ([#103](https://github.com/EZfan/honestenv/pull/103)).
- Score every audit case in a fresh verifier container when the task declares separate verifier mode, so no case is scored in the container where the solve script ran ([#70](https://github.com/EZfan/honestenv/issues/70), [#106](https://github.com/EZfan/honestenv/pull/106)). Docker and full tier states written by earlier versions are not resumable.
- Map OpenEnv grader build timeouts and unexpected exceptions to `error`; budget-skipped and error rows carry their case kind in the summary ([#109](https://github.com/EZfan/honestenv/pull/109)).

## [0.3.0] - 2026-12-02

### Added

- Add the reply-budget control, measuring probes admitted at 512 tokens per reply again at 2048 tokens ([#82](https://github.com/EZfan/honestenv/pull/82)).
- Add a third repair rung separating source length from defect count, with three trials per probe ([#83](https://github.com/EZfan/honestenv/pull/83)).
- Add a compatibility matrix and contribution guide ([#84](https://github.com/EZfan/honestenv/pull/84)).
- Add the difficulty-mechanism study: 4/6 rules, 1/6 repair and 6/6 specification probes were admitted ([#77](https://github.com/EZfan/honestenv/pull/77), [#78](https://github.com/EZfan/honestenv/pull/78), [#79](https://github.com/EZfan/honestenv/pull/79), [#81](https://github.com/EZfan/honestenv/pull/81)).
- Add `--stop-after-identical` to stop repeated trial commands ([#74](https://github.com/EZfan/honestenv/issues/74), [#80](https://github.com/EZfan/honestenv/pull/80)).
- Add per-task model trial records, difficulty admission decisions and a resumable runner covering all 40 multi-rule tasks ([#73](https://github.com/EZfan/honestenv/pull/73)).
- Add the multi-rule factory source and 40-task pack (`packs/multi_rule_factory`), with rule decisiveness and fixture integrity checks and a must-reject naive baseline ([#64](https://github.com/EZfan/honestenv/pull/64)).
- Publish the SQL dataset `D11PMINDER/honestenv-sql-vertical` on Hugging Face ([#69](https://github.com/EZfan/honestenv/pull/69)).
- Add the dataset publication guide and publication checks ([#63](https://github.com/EZfan/honestenv/pull/63)).
- Add a difficulty calibration baseline with trial records, a report, and a verification script covering all built-in tasks and a factory sample ([#65](https://github.com/EZfan/honestenv/pull/65)).

### Changed

- Rename archived experiment paths and update references, revise the SQL pilot to 0.5.2, and rebuild its dataset rows ([#76](https://github.com/EZfan/honestenv/pull/76)).
- Normalize public documentation, experiment scripts and evidence files to use generic paths, and add a repository-wide check rejecting machine-specific paths. ([#71](https://github.com/EZfan/honestenv/pull/71))
- Revise the SQL pilot pack to 0.5.1: remove the five `hard` labels after calibration, generalize replay socket instructions, and rebuild the corresponding dataset rows ([#72](https://github.com/EZfan/honestenv/pull/72)).
- Update difficulty descriptions in the pack and dataset READMEs and two quality cards to reflect observed results ([#67](https://github.com/EZfan/honestenv/pull/67)).
- Normalize local Docker socket paths in dataset audit records and remove the superseded dataset card and unpublished blog draft ([#63](https://github.com/EZfan/honestenv/pull/63)).

### Fixed

- Run factory Docker tests-precreate gates for every source and add a same-size fixture-value case; compare hardlinked test members by content in `copy_tests` ([#86](https://github.com/EZfan/honestenv/pull/86)).
- Connect trial loopback endpoints directly instead of using a proxy ([#75](https://github.com/EZfan/honestenv/issues/75), [#80](https://github.com/EZfan/honestenv/pull/80)).
- Prevent verifier shadowing in Docker audits ([#66](https://github.com/EZfan/honestenv/issues/66), [#68](https://github.com/EZfan/honestenv/pull/68)): remove existing `/tests` before copying, verify copied files, run must-accept cases in the declared verifier mode, and add a tests-precreate must-reject case.

## [0.2.0] - 2026-11-29

### Added

- Add a `test-latest-harbor` CI job ([#61](https://github.com/EZfan/honestenv/pull/61)).
- Freeze, verify, revise and retract versioned task packs, and bind trial records to task content ([#60](https://github.com/EZfan/honestenv/pull/60)).
- Add deterministic text-log and CSV-transform factory packs with lineage and Docker gate evidence ([#57](https://github.com/EZfan/honestenv/pull/57)).
- Add a model-agnostic trial runner for local OpenAI-compatible models ([#58](https://github.com/EZfan/honestenv/pull/58)).
- Add the factory funnel and default probes for the OpenEnv behavior grader ([#52](https://github.com/EZfan/honestenv/pull/52)).
- Add the 50-task SQL factory pack, lineage checks, and exposure records ([#55](https://github.com/EZfan/honestenv/pull/55)).
- Add a local SQL vertical dataset layout and deterministic builder ([#56](https://github.com/EZfan/honestenv/pull/56)).
- Warn about substring membership in Python verifier assertions (HE-008) ([#54](https://github.com/EZfan/honestenv/pull/54)).
- Derive unknown-label artifact candidates from instructions when no artifacts are declared ([#54](https://github.com/EZfan/honestenv/pull/54)).
- Add versioned case records, evidence capture and replay, behavior acceptance cases, and verifier comparison ([#26](https://github.com/EZfan/honestenv/pull/26)).
- Add bounded, resumable static audits and Docker/full execution tiers with budgets, repeats, and network control ([#43](https://github.com/EZfan/honestenv/pull/43), [#45](https://github.com/EZfan/honestenv/pull/45)).
- Add deterministic probes and semantic mutation operators for audit candidates ([#46](https://github.com/EZfan/honestenv/pull/46)).
- Add a five-task SQL vertical pilot with reference, alternative, and counterexample solutions ([#44](https://github.com/EZfan/honestenv/pull/44), [#47](https://github.com/EZfan/honestenv/pull/47)).
- Add Python verifier and configuration-comment heuristics ([#35](https://github.com/EZfan/honestenv/pull/35), [#40](https://github.com/EZfan/honestenv/pull/40)).
- Document Terminal-Bench full-scan evidence and findings, and local dataset preparation ([#34](https://github.com/EZfan/honestenv/pull/34), [#39](https://github.com/EZfan/honestenv/pull/39), [#41](https://github.com/EZfan/honestenv/pull/41), [#48](https://github.com/EZfan/honestenv/pull/48), [#49](https://github.com/EZfan/honestenv/pull/49)).

### Changed

- Set the Harbor dependency range to `harbor>=0.27.0,<1.0` ([#61](https://github.com/EZfan/honestenv/pull/61)).
- Improve Compose diagnostics and verifier delegation checks, and warn on unanchored grep ([#30](https://github.com/EZfan/honestenv/pull/30)).
- Update the bilingual README navigation and workflow diagrams ([#31](https://github.com/EZfan/honestenv/pull/31), [#36](https://github.com/EZfan/honestenv/pull/36), [#37](https://github.com/EZfan/honestenv/pull/37)).

### Fixed

- Create the reward parent directory before running the verifier ([#54](https://github.com/EZfan/honestenv/pull/54)).
- Restrict date and shuf nondeterminism checks to command positions and support local exemptions ([#42](https://github.com/EZfan/honestenv/pull/42)).

## 0.1.1

### Changed

- Make caller unit tests optional in reusable CI and report comment publication failures separately.
- Document an installed-wheel quickstart and require successful main-branch CI for the exact release commit.
- Run submitted task code in unprivileged subprocesses and keep scoring in the verifier.
- Pack a checked snapshot and reject links and special files instead of copying unchecked changes.

### Added

- A Simplified Chinese README.
- A PyPI Trusted Publisher workflow for releases and manual publishing.

## 0.1.0 - 2026-11-28

### Added

- Package metadata and installation instructions for the 0.1.0 release.
- The `job-order` and `date-shift` tasks.
- The `quoted-csv`, `text-normalize`, and `record-sort` tasks.
- The `invoice-cents`, `cut-field`, and `bind-config` tasks.
- A reusable CI workflow and composite actions with incremental Harbor runtime checks and pull request checkups.
- `honestenv pack` records a dataset manifest, and `honestenv verify-pack` checks packed tasks for changes.
- `honestenv init <org/task>` creates a task skeleton, and `honestenv check --static-only` runs checks without Docker.
- Rejection fixtures in `tests/fixtures/bad_tasks/` that check factory gates without adding tasks to the shipped pack.
- Static factory checks for image pins, verifier isolation and timeout headroom, agent network and user policy, test network access, and reward script quality.
- The `version-compare` program-repair task.
- Collaboration and hygiene files: `.gitignore`, contributing and security guidance, a code of conduct, issue and pull request templates, and project URLs.

### Changed

- Shipped tasks use a no-network environment policy.
- CI uses `actions/checkout@v7` and `actions/setup-python@v7` and runs official Docker-backed gates in a separate runtime job.

## 0.0.0

### Added

- Static gates for Harbor schema 1.4 and Harbor lint.
- Docker-backed runtime gates for oracle and empty agents.
- The `reservation-window` task.
- CLI commands to check tasks, run gates, and pack tasks.
- CI for unit tests and static gates.

[Unreleased]: https://github.com/EZfan/honestenv/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/EZfan/honestenv/compare/v0.7.0...v1.0.0
[0.7.0]: https://github.com/EZfan/honestenv/compare/v0.6.0...v0.7.0
[0.6.0]: https://github.com/EZfan/honestenv/compare/v0.5.0...v0.6.0
[0.5.0]: https://github.com/EZfan/honestenv/compare/v0.4.0...v0.5.0
[0.4.0]: https://github.com/EZfan/honestenv/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/EZfan/honestenv/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/EZfan/honestenv/compare/v0.1.1...v0.2.0