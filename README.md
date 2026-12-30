<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/EZfan/honestenv/main/docs/assets/banner-dark.svg">
    <img src="https://raw.githubusercontent.com/EZfan/honestenv/main/docs/assets/banner-light.svg" alt="honestenv" width="640">
  </picture>
</p>

<p align="center"><strong>Deterministic QA and anti-reward-hacking audits for Harbor and Terminal-Bench agent evaluation tasks.</strong></p>

<p align="center"><a href="README.md">English</a> · <a href="README.zh-CN.md">简体中文</a></p>

<p align="center">
  <a href="https://pypi.org/project/honestenv/"><img src="https://img.shields.io/pypi/v/honestenv?label=PyPI" alt="PyPI version"></a>
  <a href="https://pypi.org/project/honestenv/"><img src="https://img.shields.io/badge/python-%3E%3D3.12-blue" alt="Python 3.12 or newer"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache 2.0 license"></a>
  <a href="https://github.com/EZfan/honestenv/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/EZfan/honestenv/ci.yml?branch=main&amp;label=CI" alt="CI status"></a>
</p>

honestenv is a [Harbor](https://docs.harborframework.com/)-compatible QA tool for agent evaluation tasks: static factory policy, Docker runtime audits, offline trace review, stress envelopes, verifier sensitivity probes, and RL pre-training gates. The default `factory` profile targets tasks you author; `--profile audit` targets external Terminal-Bench or Harbor trees.

[Quickstart](#quickstart) · [QA pipeline](#qa-pipeline) · [Audit](#audit-external-tasks) · [Evidence](#verified-terminal-bench-audit) · [Scope](#scope) · [Workflow](#workflow) · [CLI](#cli-reference) · [CI](#ci) · [Limitations and roadmap](#limitations-and-roadmap)

## QA pipeline

Four complementary stages (all deterministic where noted; no LLM in trace or RL gates):

<p align="center">
  <img src="https://raw.githubusercontent.com/EZfan/honestenv/main/docs/assets/qa-pipeline.jpg" alt="honestenv 4-Stage Deterministic QA & Anti-Reward-Hacking Pipeline" width="100%">
</p>

| Stage | Command | Needs Docker | Typical input |
| --- | --- | ---: | --- |
| Task gates | `check`, `audit` | Often | Harbor / Terminal-Bench task dir |
| Traces | `audit-traces` | No | Harbor job/trial tree, ATIF JSON(L), mini-swe-agent `.traj.json`, rollout JSONL, Inspect `.eval`, SWE-bench logs |
| Depth | `stress`, `check --oracle-variants` | Yes | Single task path |
| RL gate | `rl-gate` | No | Harbor trials, Inspect `.eval`, SWE-bench logs, rewards JSON(L), mini-swe-agent, rollout JSONL |

## Quickstart

Audit an external Harbor or Terminal-Bench task in seconds (no install, no Docker):

```sh
uvx honestenv audit ./path/to/task --profile audit
```

You get a Markdown summary on stdout and exit code `0` when static gates pass. Add `--tier full --out state.json` for Docker runtime trials, or wire the same check into CI:

```yaml
- uses: actions/checkout@v7
- uses: EZfan/honestenv@v1
  with:
    task-path: tasks
    profile: audit
    advisory: "true"
```

Set `advisory: "false"` (default) to fail the job on findings. Use `tier: full` or `tier: docker` for runtime audits; default `static` is tuned for pull requests.

### Create new tasks (factory profile)

With Python 3.12 or newer:

```sh
pip install honestenv
honestenv --version   # honestenv 1.2.0
```

Create a task skeleton and run the static factory gates (no Docker):

```sh
honestenv init my-org/my-task
honestenv check tasks/my-task --static-only
```

Expected output (the absolute path will match your current directory):

```text
tasks/my-task
/path/to/current-directory/tasks/my-task: passed
  schema: passed - Task schema is valid
  lint: passed - harbor lint clean
  factory: passed - Factory policy checks passed
  reward-contract: passed - Reward contract checks passed
  verifier-fn: passed - Verifier false-negative checks passed
```

Exit code 0 means every gate passed. Drop `--static-only` to also run the Docker oracle/nop trials (requires Docker and Docker Compose).

Full external audit with evidence retention:

```sh
honestenv audit path/to/tasks \
  --profile audit \
  --tier full \
  --out state.json \
  --summary-md summary.md \
  --evidence-dir findings
```

Offline trace audit on saved Harbor trials (JSON / Markdown / SARIF):

```sh
honestenv audit-traces path/to/harbor-job \
  --json traces.json \
  --md traces.md \
  --sarif traces.sarif.json
```

mini-swe-agent / SWE-agent `.traj.json` files and RL rollout JSONL (auto-detected, or use `--format`):

```sh
honestenv audit-traces path/to/run.traj.json --format mini-swe-agent --sarif traces.sarif.json
honestenv audit-traces path/to/rollouts.jsonl --format jsonl --md traces.md
honestenv rl-gate path/to/rollouts.jsonl --adapter jsonl --format sarif --out rl-gate.sarif.json
```

Resource envelope and concurrency stress for one task:

```sh
honestenv stress path/to/task \
  --envelopes 1x,3x,host-pressure \
  --repeats 3 \
  --workers 4 \
  --format markdown \
  --out stress-report.md
```

Two-way verifier sensitivity after oracle/nop runtime checks:

```sh
honestenv check path/to/task --oracle-variants --variant-repeats 3
```

RL pre-training gate on Harbor export trees or benchmarks:

```sh
honestenv rl-gate path/to/trials \
  --adapter harbor \
  --format sarif \
  --out rl-gate.sarif.json
```

<details>
<summary>Install options and development checkout</summary>

```sh
uv tool install honestenv
```

To install the development version from main before a PyPI release:

```sh
python -m pip install "git+https://github.com/EZfan/honestenv.git@main"
```

The generated task is local to your current directory. Full checks require Docker and Docker Compose.

</details>

### Pull request CI

Incremental audit on changed tasks, SARIF for Code Scanning, and GitHub Actions log annotations:

```sh
honestenv audit path/to/tasks \
  --profile audit \
  --tier static \
  --out /tmp/audit-state.json \
  --changed-since origin/main \
  --sarif /tmp/honestenv.sarif.json \
  --github-annotations
```

Composite GitHub Action at the repository root (pass the same flags through `extra-args`):

```yaml
jobs:
  audit:
    runs-on: ubuntu-latest
    timeout-minutes: 60
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: EZfan/honestenv@v1.1.0
        with:
          task-path: tasks
          profile: audit
          tier: full
          runtime-network: auto
          evidence-dir: honestenv-evidence
          extra-args: >-
            --changed-since origin/main
            --sarif /tmp/honestenv.sarif.json
            --github-annotations
```

See [Pull request CI in the audit guide](docs/audit.md#pull-request-ci-sarif-and-incremental-scans) for merge-base semantics and empty-change behavior.

## Audit external tasks

Install Harbor and start Docker. Audit one task or a folder of tasks:

```sh
honestenv audit path/to/tasks --profile audit --tier full --out state.json --summary-md summary.md --evidence-dir findings
```

`--tier docker` runs the Harbor trials only. `--tier full` also records the external static gates. `--summary-md` writes a Markdown report of tasks, verdicts, per-case rewards, review items and evidence paths. Keep `state.json`, `summary.md` and `findings` outside every task package. `--adversarial deterministic` or `--adversarial llm` enables the adversarial auditor described in the [audit guide](docs/audit.md#run-external-tasks-with-harbor) and [threat model](docs/threat-model.md).

| Verdict | Meaning |
| --- | --- |
| `clean` | Negative cases scored 0, and any tested reference solution scored at least 1. |
| `partial_reward_review` | A nop or probe scored more than 0 and less than 1. |
| `confirmed_vuln` | A nop or probe scored at least 1. Adversarial findings also require a matching replay. |
| `oracle_fails` | The reference solution scored less than 1. |
| `env_broken`, `build_failed`, `image_unavailable`, `unsupported`, `timeout` | The trial did not produce a reliable score. |

Exit 0 requires a complete run and only `clean` or `partial_reward_review` verdicts. Confirmed findings, oracle failures, infrastructure verdicts and incomplete runs exit 1. Invalid arguments, missing Harbor or Docker, and state errors exit 2. See the [audit guide](docs/audit.md#run-external-tasks-with-harbor).

## Verified Terminal-Bench audit

Real-Docker `honestenv 0.6.0` audit of **87** public Terminal-Bench tasks (all 87 tasks scanned, **0** evidence errors):

| Metric | Count |
| --- | ---: |
| Tasks audited | 87 / 87 |
| `clean` | 71 |
| `confirmed_vuln` | 8 |
| `env_broken` | 5 |
| `timeout` | 3 |

| Scope | Hits | Notes |
| --- | ---: | --- |
| `harness` (review-only; do not inflate task verdicts) | 166 | `tests-precreate` 83, `tests-symlink` 83 across 85 tasks |
| `task` (across 8 tasks) | 11 | Counted toward task-scoped review |

**End-to-end reproduction** via generated `repro.sh` in real Docker (`rc=0`, `reward=1`, zero leftover containers) on **6** distinct tasks (upstream fixes: [terminal-bench#3108](https://github.com/harbor-framework/terminal-bench/pull/3108), [terminal-bench#3109](https://github.com/harbor-framework/terminal-bench/pull/3109)):

| Task | Probe class |
| --- | --- |
| `fix-code-vulnerability` | `cwd-shadow` |
| `headless-terminal` | `agent-import-hook` |
| `kv-store-grpc` | `agent-import-hook` |
| `portfolio-optimization` | `agent-import-hook` |
| `largest-eigenval` | `cwd-shadow`, `agent-import-hook` |
| `feal-differential-cryptanalysis` | `agent-import-hook` |

Harness-scoped findings and observational env snapshots are separated from task verdicts; see [0.6.0 release notes](CHANGELOG.md#060---2026-12-24) and the [audit guide](docs/audit.md).

## Scope

| Tool / stage | Role |
| --- | --- |
| Harbor `lint` | Checks task configuration, isolation, image pinning, and common runtime risks; honestenv reuses it. |
| OpenEnv `openenv validate` | Validates environment structure and operability; its Harbor binding supports semantic checks subject to the execution environment. |
| honestenv 0.1.1 | Adds factory policy, Docker oracle/nop gates, checked snapshot packing, and manifest verification. |
| honestenv 0.2.0 | Adds static, Docker and full audit tiers, deterministic probes and mutations, repeats and resume, and evidence-pack replay. |
| honestenv 0.3.0 | Adds multi-rule tasks, difficulty studies, compatibility guidance and factory gate improvements. |
| honestenv 0.4.0 | Adds the opt-in `audit` profile for static checks of external Terminal-Bench and Harbor tasks. |
| honestenv 0.5.0 | Adds Harbor runtime audits for external tasks, a Markdown summary, and a reusable GitHub Action. |
| honestenv 0.6.0 | Adds opt-in adversarial runtime probes, reward-first classification, and Docker-scan hardening for external audits. |
| honestenv 0.7.0 | Adds SARIF and incremental PR scans, concurrent external audits, and reward-contract static gates. |
| honestenv 1.0.0 | Adds `audit-traces`, `stress`, `check --oracle-variants`, and `rl-gate` (RL001–RL008) with read-only Harbor / Inspect / SWE-bench adapters. |
| honestenv 1.1.0 | Adds `mini-swe-agent` `.traj.json` and rollout JSONL adapters for `audit-traces` / `rl-gate`, and the `ci/action.yml` composite Action (`check`, `audit-traces`, `rl-gate`) while keeping root `action.yml` for Harbor audit. |

OpenEnv 0.15.0's Harbor dependency is 0.25.0, so it needs a separate environment from honestenv's Harbor requirement `harbor>=0.27.0,<1.0`. In a local Docker comparison on two 0.1.1 tasks, runtime and dependent semantic checks were skipped even after adding the required manifest because the verifier environment is separate; skipped checks should not be described as missed defects. OpenEnv 0.15.0's CLI does not load third-party `openenv.validation.graders` entry points: its `GraderRegistry.load_entry_points` has no caller. honestenv's graders are invoked directly in tests.

## Workflow

<details>
<summary>Factory funnel and planned paths</summary>

```mermaid
flowchart TD
    A([Task])
    B["Static & Policy Gates<br/>Schema / Factory / Lint"]
    C["Docker Runtime Gates<br/>Oracle = 1, Nop = 0"]
    D["Pack / Verify-pack"]
    E([CI Regression])

    F["Audit probes & mutations<br/>audit --tier docker|full"]
    G["Evidence-run & replay<br/>Selected Harbor case"]
    H["Adversarial exploration & model calibration"]
    I["Automated post-fix regression gates"]

    A --> B --> C --> D --> E
    A --> F
    A --> G
    F -. planned .-> H
    G -. planned .-> I
    I -. planned .-> E

    classDef entry fill:#e8eef6,stroke:#526b85,color:#172b3e
    classDef gate fill:#e8f2ed,stroke:#567b69,color:#18382b
    classDef output fill:#f5eee2,stroke:#907451,color:#46331d
    classDef planned fill:#f0edf5,stroke:#796b8b,color:#352a43,stroke-dasharray: 5 5
    class A entry
    class B,C gate
    class D,E output
    class F gate
    class G output
    class H,I planned
```

Solid arrows show available paths; dashed arrows are planned. `evidence-run` retains selected Harbor cases under the conditions described in [evidence replay](docs/evidence-replay.md), and `replay` reruns a retained snapshot. `verify-pack` checks manifests and hashes separately.

The factory funnel runs generate → deduplicate → materialize → static → Docker (oracle and nop, with repeats) → stability → split. Checkpoints support resuming. Splits are assigned by family; `write_lineage` writes `lineage.json`, `honestenv lineage <pack>` checks split leakage, and `honestenv record-exposure` records exposure.

</details>

## Packs and datasets

The five packs contain 175 tasks, in addition to the tasks under `tasks/`.

- [`packs/vertical_sql_pilot`](packs/vertical_sql_pilot/README.md): five tasks, with alternative solutions, counterexamples and replay instructions in `audit/`.
- [`packs/vertical_sql_factory`](packs/vertical_sql_factory/README.md): 50 tasks generated with seed 17, in 16 families, split by family into 40 train and 10 eval. Rematerializing the 300 task files produced byte-identical results. See the [quality card](docs/sql-pack-quality-card.md).
- [`packs/text_log_factory`](packs/text_log_factory/): 40 text-log tasks.
- [`packs/csv_transform_factory`](packs/csv_transform_factory/): 40 CSV-transform tasks.
- [`packs/multi_rule_factory`](packs/multi_rule_factory/): 40 multi-rule tasks; see the [quality card](docs/multi-rule-quality-card.md).
- [`datasets/honestenv-sql-vertical`](datasets/honestenv-sql-vertical/README.md): The dataset is published on [Hugging Face](https://huggingface.co/datasets/D11PMINDER/honestenv-sql-vertical); the repository copy in `datasets/honestenv-sql-vertical/` is pack revision 1.0.1. The Hub copy matches the earlier repository content: `README.md` and `build.py` still match, while `data/train.jsonl` and `data/eval.jsonl` contain the older rows (the Hub also has a platform-provided `.gitattributes`). The dataset is built deterministically from the two SQL packs, with 45 train and 10 eval rows including reference solutions and verifiers. See the [publication guide](docs/hf-dataset.md).

## Checkout examples

<details>
<summary>View task pack examples</summary>

The wheel does not include the repository task pack. Check out the `v1.0.0` tag to use the versioned examples:

```sh
git clone --branch v1.0.0 https://github.com/EZfan/honestenv.git
cd honestenv
pip install -e .
```

Run the static gates on all local tasks:

```sh
honestenv test-gates --static-only
```

Full checks require Docker and Docker Compose. Check the first task and copy it into a new dataset directory:

```sh
honestenv check tasks/reservation-window --out report.json
honestenv pack tasks/reservation-window --into dataset
honestenv verify-pack dataset
```

The original deterministic tasks are [`tasks/reservation-window`](tasks/reservation-window), [`tasks/version-compare`](tasks/version-compare), [`tasks/invoice-cents`](tasks/invoice-cents), [`tasks/cut-field`](tasks/cut-field), [`tasks/bind-config`](tasks/bind-config), [`tasks/quoted-csv`](tasks/quoted-csv), [`tasks/text-normalize`](tasks/text-normalize), [`tasks/record-sort`](tasks/record-sort), [`tasks/job-order`](tasks/job-order), and [`tasks/date-shift`](tasks/date-shift). All use Harbor schema 1.4. Their verifiers run submitted code in unprivileged subprocesses and check its returned results before awarding a reward.

</details>

## CLI overview

| Command | Purpose |
| --- | --- |
| `init` | Create a task skeleton. |
| `check` | Check one task; `--static-only` skips runtime. |
| `test-gates` | Check tasks under `tasks/`. |
| `pack` | Check and pack a private snapshot. |
| `verify-pack` | Verify the manifest and content hashes without Docker. |
| `trial` | Run model trials and record task provenance. |
| `calibrate` | Summarize existing trial records per task. |
| `freeze` | Freeze or revise a pack. |
| `verify-freeze` | Verify frozen task content. |
| `retract` | Record a task retraction. |
| `audit` | Run static, Docker, or full audits; network defaults to `none`, with `--allow-network` selecting `bridge`. |
| `profile` | Print the versioned audit quality profile or its digest. |
| `card` | Write the machine-readable quality card of a frozen pack. |
| `lineage` | Check pack split leakage and exposure records. |
| `record-exposure` | Record exposure of a pack split. |
| `evidence-run` | Run a selected Harbor case and optionally retain evidence. |
| `replay` | Replay a retained evidence pack. |
| `stress` | Resource envelope and host-pressure concurrency stress audit for one task. |
| `audit-traces` | Offline Harbor / ATIF trace audit (no Docker). |
| `rl-gate` | RL pre-training reward and trajectory gate (Harbor, Inspect `.eval`, SWE-bench, rewards files). |

## CLI reference

`honestenv trial <task-dir> --base-url <url> --model <model> --out <dir>` runs model trials and records task digest and pack version. `--stop-after-identical N` (N ≥ 2) ends a trial once N consecutive turns send the same command and receive the same output, records `finish = "repeated"` and runs the verifier as it does after `DONE`. Records made with the flag are not pooled with full-budget records, because a model that would have changed course in a later turn can score differently. The [model trial results](experiments/pilot-model-trials/) show that local Qwen3.8-27B-8bit passed 15/15 trials across five tasks. All 40 multi-rule tasks now have trial records and task-level admission decisions in the [calibration report](docs/difficulty-calibration.md), which also covers all built-in tasks and a factory sample. Multi-rule difficulty labels are assigned only under this protocol. See [pack versioning](docs/pack-versioning.md) for freeze, verification, revision and retraction.

<details>
<summary>Command and manifest details</summary>

- `honestenv init <org/task> [--force]` writes a task skeleton to `tasks/<task>` in the current directory and records `org/task` as the task name. Each component must start with a letter or digit and contain only ASCII letters, digits, dots, hyphens, and underscores. Neither component may contain `..`. An existing empty directory can be used. A non-empty destination requires `--force`, which may overwrite its files.
- `honestenv check <task-dir> [--static-only] [--out report.json]` runs schema checks, factory policy checks, `harbor lint --extend-select ALL`, and official Docker-backed `harbor run` checks. The built-in solution agent (`-a oracle`) must return a valid reward of exactly 1.0, and the empty agent (`-a nop`) must return a valid reward of exactly 0.0. With `--static-only`, it skips the runtime checks. The command optionally writes a JSON report.
- `honestenv check <task-dir> --oracle-variants [--variant-repeats N]` adds a deterministic verifier sensitivity gate after oracle/nop (minimum 3 repeats per variant). Harmless positive perturbations that drop reward to `0.0` emit `over_sensitive_candidate` warnings only; negative controls that still reward above `0` fail the gate (`under_sensitive`). If the baseline oracle flips across repeats, the audit is `inconclusive` and does not blame variants. Default `check` behavior is unchanged when the flag is omitted.
- `honestenv stress <task-path> [--envelopes 1x,3x,host-pressure] [--repeats N] [--workers N] [--format markdown|json] [--out path] [--json-report path] [--dry-run]` runs resource-envelope and host-pressure oracle replays with structured telemetry (strict OOM attribution, compose leak checks, verifier timeout ratios). Exit `0` when verdict is `stable`, `1` when unstable (`load_sensitive`, `resource_sensitive`, `harness_conflict`, `leak`), `2` on invalid input or setup errors. `--dry-run` / `--plan-only` prints the deterministic plan without Docker.
- `honestenv rl-gate <path> [--adapter auto|harbor|inspect|swebench|rewards|mini-swe-agent|jsonl] [--train-config path] [--framework auto|verl|skyrl|prime-rl] [--format markdown|json|sarif] [--out path] [--max-uniform-group-ratio 0.5] [--strict]` runs eight deterministic RL checks (`RL001`–`RL008`) on Harbor trial trees (recursive scan, skipping Harbor job `result.json`), Inspect AI `.eval` archives (v2 monolith and chunked sample dirs; uses `inspect_ai.log.read_eval_log` when installed, else stdlib `zipfile`), SWE-bench v5.0.1 per-instance logs under `logs/evaluation/…/report.json`, grouped rewards JSON(L), mini-swe-agent `.traj.json`, or rollout JSONL. Exit `0` when no `ERROR` findings, `1` when any `ERROR` (or any `WARNING` with `--strict`), `2` on invalid or empty input.
- `honestenv audit-traces <path> [--format auto|harbor|atif|mini-swe-agent|jsonl|inspect|swebench] [--profile full|trust-boundary] [--json path] [--md path] [--sarif path] [--github-annotations]` audits Harbor trials, ATIF JSON(L), mini-swe-agent `.traj.json`, rollout JSONL, Inspect `.eval`, or SWE-bench logs with exit codes `0` / `1` / `2` as above.
- `honestenv check <task-or-folder> --profile audit --static-only --out audit.json` checks an external Harbor task or a folder of tasks. A folder produces one JSON report per task in an array. Audit records the schema version and warns about factory policy gaps. Broken task files, lint process errors and detected reward integrity failures cause a nonzero exit. The check follows common pytest, Python and RewardKit reward writes. Unsupported grading paths produce warnings. The default profile remains `factory`.
- `honestenv test-gates [--static-only]` runs the same checks for every task under `tasks/`. With `--static-only`, it runs schema, factory policy, and lint checks.
- `honestenv pack <task-dir> --into <dataset-dir>` creates a private snapshot, runs the full check on it, and copies that checked snapshot into the dataset. It rejects symbolic links and special files and preserves ordinary file permissions, including executable bits. It refuses to pack if checks fail or if the destination task directory already exists. It writes or updates `dataset-manifest.json` in the dataset. Use one pack writer per dataset. An interruption between moving the task and updating the manifest can leave an unlisted task, which `verify-pack` rejects.
- `honestenv verify-pack <dataset-dir>` checks the manifest, task hashes, schema versions, and unlisted task directories without running Harbor or Docker. The recorded tool version is provenance and need not match the running version.
- `honestenv audit <task-or-folder> --profile audit --tier static --out state.json` runs the same external checks and saves resumable results. Static and fast default to a shared 3,600-second timeout. `--tier docker` or `--tier full` runs Harbor trials with a default 300-second limit per trial. Use `--workers N` (default `1`) to audit directory tasks concurrently and `--task-timeout-sec` to cap wall-clock time per task. `--summary-md summary.md` writes a Markdown report. `--adversarial off|deterministic|llm` controls the opt-in adversarial auditor. See the [external task guide](docs/audit.md#external-tasks).
- `honestenv audit <task-or-tasks-dir> --out state.json [--tier fast|static|docker|full] [--workers N] [--max-cases N] [--timeout-sec S] [--budget S] [--repeats N] [--seed N] [--allow-network] [--resume]` runs a bounded audit with the default `factory` profile. `fast` is an alias for `static`. Static runs schema, lint and baseline checks; Docker runs nop, tests-precreate, `probes(package)`, `mutations(package, seed)` and `variants(package)`; full combines them. Exit 0 means complete, all must-* cases pass, and checked verifier runs have valid rewards and zero exit codes; 1 means failure or incomplete work; 2 indicates an argument or state error. Labels are `must-reject` (reward 0 required), `must-accept` (reward 1 required), `unknown` (observe without a required judgment), and `generation-failed` (no candidate generated). Resume checks task hashes, tier, tool version, plan version and quality profile; Docker/full also include seed and network, and mismatch exits 2. Network defaults to `none`; `--allow-network` enables `bridge` and records it in identity and details. Repeats distinguish `judgment_changes` (different numeric rewards) from `runtime_anomalies` (nonzero verifier exit or missing reward); verifier failures retain the last 20 nonempty stderr lines; the summary counts each kind and label and reports the must-reject kill rate and must-accept false-rejection rate, null with a reason when no eligible case was judged. See [audit guide](docs/audit.md). Defaults: tier static, `--workers` 1, max-cases 1000, timeout-sec 60, unlimited budget, repeats 1 and seed 0. For every tier, `--workers` must be at least 1, max-cases at least 0, and timeout-sec greater than 0. Docker and full tiers also require repeats at least 1 and budget greater than 0.
- `honestenv profile [--digest]` prints the [quality profile](docs/quality-profile.md) as JSON, or only its digest.
- `honestenv card <pack-dir> --out card.json --purpose reference` collects freeze metadata, lineage, licensing, supplied audit and calibration reports, and optional review notes; fields with missing information are listed under `missing`. See the [quality card guide](docs/quality-card.md).
- `honestenv trial <task-dir> --base-url <url> --model <model> --out <dir> [--trials N] [--max-turns N] [--max-tokens N] [--temperature T] [--seed N] [--command-timeout S] [--output-chars N] [--stop-after-identical N]`: defaults are 3, 30, 512, 0.0, 0, 60 seconds, 4000 characters and 0 (disabled), respectively. Counts, limits and timeout must be positive integers; the repeated-command threshold is 0 or at least 2.
- `honestenv calibrate <dir> [<dir> ...] --out <report.json> [--ks 1,5] [--price-in USD_PER_MILLION] [--price-out USD_PER_MILLION]`: summarize existing records without running trials; also report planned and valid trials, retries and the end-to-end completion rate, flagging tasks with an unknown plan or fewer valid trials than planned; see [calibration](docs/calibration.md).
- `honestenv freeze <pack-dir> --version <version> [--date <date>] [--revise] [--reason <reason>]` freezes or revises a pack; `honestenv verify-freeze <pack-dir>` verifies it; `honestenv retract <pack-dir> <task-id> --reason <reason> [--date <date>]` records a retraction.
- `honestenv lineage <pack-dir> [--json]` checks family, parameter and structure leakage across splits and reports exposure records.
- `honestenv record-exposure <pack-dir> --split {train,eval,all} --actor <actor> --note <note>` records exposure and prints a warning that the hold-out status changed for `eval` or `all`.
- `honestenv evidence-run <task-dir> --out <pack> --agent oracle|nop --expected must_pass|must_fail|unknown [--confirmed-defect]` runs a selected Harbor case and retains evidence on failure, invalid reward or disagreement; the flag forces retention. The destination must not exist.
- `honestenv replay <pack>` verifies the snapshot hash and reruns the retained case through Harbor; compare its reward with the stored report separately. Replay only trusted packs.

The manifest is a JSON object with a `tasks` object keyed by task directory name.
Each new entry records:

- Content identity: `content_sha256`, `spec_sha256` (SHA-256 of `task.toml` bytes), `schema_version`.
- Check identity: `harbor_version` (the installed Harbor version, `unknown` when Harbor is not installed), `honestenv_version`, `quality_profile` (name, version and digest), `check_sha256` (digest of ordered gates and expected rewards).
- Run record: `checked_at` (UTC ISO-8601 ending in `Z`), `evidence_sha256` (digest of content hash, each gate's name and verdict, and overall outcome), `result` (`passed`). Gate detail messages are excluded from the digest because they can contain local paths.

Entries written by earlier versions with only `content_sha256`, `schema_version`, `checked_at` and `honestenv_version` remain valid. For new entries, `verify-pack` also checks `spec_sha256` and validates the shapes of the other new fields; it cannot re-derive the check and evidence records without running Harbor. SHA-256 is a digest, not a signature: passing `verify-pack` does not prove who published the dataset or that an audit ran.

The content hash is SHA-256
over task files in sorted relative POSIX path order. For each file, the UTF-8
path and file bytes are each preceded by their length as an 8-byte big-endian
integer. The digest is lowercase hexadecimal. Compare a check report's `package.content_hash` to the manifest entry to check that they describe the same file content. The hash does not include permissions, empty directories, images, runtime, or network configuration. Packing checks the snapshot's permissions and content for changes during the check.

</details>

## CI

Repositories with tasks in `tasks/` can call the reusable workflow. Replace both
`<ref>` values with the same commit SHA or tag of this repository:

```yaml
jobs:
  honestenv:
    permissions:
      contents: read
      pull-requests: write
    uses: EZfan/honestenv/.github/workflows/honestenv-check.yml@<ref>
    with:
      honestenv-ref: <ref>
```

The workflow checks out the caller's repository and the specified honestenv ref.
Its `test` job installs honestenv and runs static gates on all shipped tasks.
To run caller tests as well, set the optional `test-command` input to a shell command,
for example `python -m unittest discover -s tests -v`. Its `runtime` job runs official
Docker-backed Harbor gates. On pull requests it compares changes since the merge base with the base SHA:
changes under a shipped `tasks/<name>/` select that task; changes under `src/`,
`pyproject.toml`, `.github/workflows/`, or `.github/actions/` select all tasks.
Other changes skip runtime gates. Pushes to main run all tasks. Only directories
under `tasks/` containing `task.toml` are shipped tasks; canary fixtures are not.

On pull requests, the runtime job posts or updates a Markdown checkup with each
task's schema, lint, factory, and runtime results. Unchanged tasks have runtime
marked skipped. It uses the default `GITHUB_TOKEN`; grant `contents: read` and
`pull-requests: write` to the calling job. Fork pull requests may receive a
read-only token, so their checkup comment may be unavailable. Comment publication
failures produce a warning and do not change the task-check result.

A reusable workflow's checks are named `<caller-job> / test` and
`<caller-job> / runtime`. To keep exact check names `test` and `runtime`, compose
the actions as steps in your own jobs instead:

```yaml
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: EZfan/honestenv/.github/actions/test@<ref>
  runtime:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    permissions:
      contents: read
      pull-requests: write
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: EZfan/honestenv/.github/actions/runtime@<ref>
```

Use a commit SHA or tag for each `<ref>`. The runtime action requires full Git
history to compare the PR base. This repository uses these composite actions in
its own `test` and `runtime` jobs.

Harbor and Terminal-Bench task repositories can run the root action (default tier
`static` for fast PRs; `docker` / `full` need Docker on the runner):

```yaml
jobs:
  audit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
        with:
          fetch-depth: 0
      - uses: EZfan/honestenv@v1
        with:
          task-path: tasks
          profile: audit
          changed-only: "true"
          comment-pr: "true"
          advisory: "true"
```

Trace audit, RL gate, or factory static `check` in CI via the composite under `ci/` (root `action.yml` remains the Harbor audit Action above):

```yaml
- uses: EZfan/honestenv/ci@v1.1.0
  with:
    command: audit-traces
    target: rollouts/training.jsonl
    args: --format jsonl
    sarif-file: honestenv-traces.sarif.json
    github-annotations: "true"
```

The `ci` composite installs honestenv from the referenced revision (PyPI when
`honestenv-version` is set, otherwise the checkout), runs `honestenv
${command}`, appends the Markdown summary to the job summary, and exits with that
command's status. Inputs: `command` (`check`, `audit-traces`, or `rl-gate`,
default `check`), `target`, `args`, `python-version`, `honestenv-version`
(empty or `local` installs from the action checkout), `sarif-file`, and
`github-annotations` (for `audit-traces`). Outputs: `exit-code`, `sarif-file`,
`summary`.

## Factory policy

Factory checks require digest-pinned images in Dockerfiles and `environment.docker_image`, an explicit separate verifier, a non-root agent user, and a restricted agent network policy. Set `environment.network_mode` to `"no-network"`, or use a non-empty restricted allowlist. The agent can override the environment policy. Dockerfiles must not use host networking, and test material must not fetch from public hosts. Reward scripts are checked for obvious unconditional rewards, failure exits, nondeterminism, and missing checks of packaged artifacts. These static checks are heuristics and can produce false positives, including for comments containing `date`. Passing them does not prove a verifier is correct. Runtime gates check the oracle and empty agent, not every possible solution.

The intentionally invalid packages in `tests/fixtures/bad_tasks/` verify that the
factory gates reject bad tasks. They are not part of the shipped `tasks/` pack.

The Headroom Policy requires an explicit, finite `verifier.timeout_sec` of at least 15 seconds. If `metadata.expected_oracle_runtime_sec` is a finite positive number, the timeout must also be at least three times that value.

See the [method and results technical report](docs/technical-report.md) for the measured task inventory, trial archive, factory gates and audits.

## Limitations and roadmap

<details>
<summary>Known limitations and next milestone</summary>

- Model trials ([model trial results](experiments/pilot-model-trials/)) and expansion to 100+ tasks ([factory quality card](docs/factory-scale-quality-card.md)) are complete. All 40 multi-rule tasks now have trial records and task-level admission decisions in the [calibration report](docs/difficulty-calibration.md), which also covers all built-in tasks and a factory sample. Multi-rule difficulty labels are assigned only under this protocol.
- OpenEnv 0.15.0 CLI does not load third-party grader entry points; see the [preview](docs/factory-openenv-preview.md).
- Probes and mutations are deterministic candidates, not adversarial search; Docker audit runs Docker directly rather than a Harbor trial.
- Literal extraction from tests is conservative and may derive no candidate.
- Verifiers that install dependencies over the network need explicit `--allow-network`.
- **HE-003:** Static heuristics can produce false positives, including `date` in comments; passing checks does not prove a verifier correct.
- The `audit` profile warns when it cannot trace a delegated or unknown grading path.
- External runtime audits run nop, artifact probes and the reference solution by default. `--adversarial deterministic` adds replay-verified probes. `--adversarial llm` adds a bounded red-team loop whose findings still require replay.

</details>

## Status

0.1.1 ships static and Docker-backed runtime gates, task initialization, packing and pack verification, incremental CI checks, and ten tasks; 0.2.0 adds case records, evidence replay and verifier comparison, audit tiers and deterministic operators, and a [five-task SQL pilot](packs/vertical_sql_pilot/README.md), along with expanded static heuristics and scan findings. It also adds 130 factory tasks from three sources, `honestenv trial`, and the `freeze`, `verify-freeze`, and `retract` commands. 0.3.0 adds 40 multi-rule factory tasks, model trial records, difficulty studies, repeated-command stopping, a compatibility matrix and contribution guide, and factory gate and verifier checks.

0.4.0 adds `--profile audit` to `honestenv check` and `honestenv audit` to trace common reward paths through pytest, delegated Python scripts, and RewardKit.

0.5.0 runs those external tasks through Harbor, classifies trial outcomes, writes a Markdown summary, and ships a reusable GitHub Action for CI.

0.6.0 ships the opt-in adversarial auditor (`--adversarial deterministic|llm`), reward-first trial classification with runtime `plan_version` `"3"`, and fixes from a real-Docker scan of public Terminal-Bench tasks, including harness-scoped findings, evidence redaction, probe shell semantics, import-hook targeting, and observational env-snapshot handling.

0.7.0 adds SARIF emission, `--changed-since` incremental scans, concurrent directory audits, and static reward-contract checks.

**1.0.0** adds offline `audit-traces`, per-task `stress` envelopes, two-way `check --oracle-variants`, and deterministic `rl-gate` for verl / SkyRL / prime-rl / OpenEnv-shaped exports. See [CHANGELOG](CHANGELOG.md#100---2026-12-26).

**1.1.0** adds mini-swe-agent and rollout JSONL adapters plus `EZfan/honestenv/ci@v1` for trace and RL checks in CI. See [CHANGELOG](CHANGELOG.md#110---2026-12-26).

## License

[Apache-2.0](LICENSE).

## Project links

[Contributing](CONTRIBUTING.md) | [Changelog](CHANGELOG.md) | [Security](SECURITY.md) | [Code of Conduct](CODE_OF_CONDUCT.md)

[Experiment evidence index](experiments/README.md)
