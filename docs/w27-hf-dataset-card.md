---
language:
  - en
license: apache-2.0
task_categories:
  - reinforcement-learning
tags:
  - harbor
  - agent-evaluation
  - programming
pretty_name: honestenv reference Harbor tasks
size_categories:
  - n<1K
---

# honestenv reference Harbor tasks

This is a **local preparation card**, not a published Hugging Face dataset. It describes the ten English-language, synthetic programming and configuration repair tasks in `tasks/` of [honestenv](https://github.com/EZfan/honestenv), licensed under Apache-2.0. Each task includes instructions, an environment, a reference solution, and a verifier. The intended use is development and evaluation of agent task infrastructure; these easy reference tasks do not represent broad real-world software engineering performance or a validated training benchmark.

## Task inventory

| Task | Repair objective |
| --- | --- |
| bind-config | Set the application bind configuration. |
| cut-field | Extract a field from delimited lines. |
| date-shift | Shift Gregorian dates by signed days. |
| invoice-cents | Calculate invoice amounts using integer cents. |
| job-order | Order jobs with prerequisites. |
| quoted-csv | Parse a CSV row with quoted fields. |
| record-sort | Sort records by quantity and name. |
| reservation-window | Check membership in a reservation interval. |
| text-normalize | Normalize whitespace and Unicode case. |
| version-compare | Compare dotted numeric versions. |

All ten declare Harbor schema `1.4`, difficulty `easy`, category `programming`, a separate verifier environment, restricted agent networking and a non-root agent. These declarations and the gates below do not establish resistance to every verifier shortcut or guarantee isolation on every backend.

## Quality card and local validation

On 2026-11-29, all 10 source tasks were packed sequentially into `/tmp/honestenv-w27-dataset` from honestenv commit `3d0c5da9487a8e5a6c13755d2f7f4543d3b39189`. Every task passed schema, lint and factory checks, and its local Harbor runs exited successfully with oracle reward 1.0 and nop reward 0.0. The run used honestenv 0.1.1, Harbor 0.27.0, Python 3.13.18 and Docker Server 29.5.2 on the dedicated `colima-honestenv` instance with Docker Compose. This is a local result, not a cross-platform reproducibility claim.

`honestenv verify-pack /tmp/honestenv-w27-dataset` exited 0. The resulting `dataset-manifest.json` contains exactly the ten inventory names, each with schema version `1.4`, honestenv version `0.1.1`, a content SHA-256 and a UTC check timestamp; timestamps span `2026-11-29T02:34:54.276477Z` through `2026-11-29T02:44:58.099114Z`. The manifest file itself has SHA-256 `1a4b09b5a71a8317a5b90cf2654d679f2dc35db7308b15bc62518e746be265ad`. The digest identifies this particular local run; a fresh pack will record new timestamps and produce a different manifest digest.

The pack operation snapshots each source task, checks schema, lint and factory policy, and runs both the oracle and nop through Harbor before writing the task and manifest. The expected rewards are 1.0 and 0.0 respectively, with successful Harbor process exits required. Passing these checks is a baseline, not proof that instructions, all hidden cases, verifier semantics, adversarial robustness, portability, or training value have been independently validated. `verify-pack` validates manifest structure, recorded task content hashes and schema versions, and detects unlisted task directories; it does **not** rerun Docker, Harbor, solutions or verifiers. Manifest timestamps and tool versions are provenance, not replay evidence.

## Loading and execution boundaries

The official [Datasets Harbor loader](https://huggingface.co/docs/datasets/en/harbor_load) reads task directories without running images, agents or verifiers. With a version of `datasets` that includes the Harbor loader, the local packed directory can be read with the following one-line example (imports included):

```python
from datasets import load_dataset; dataset = load_dataset("/tmp/honestenv-w27-dataset")
```

The official [TRL Harbor integration](https://huggingface.co/docs/trl/harbor) expects a local parent directory containing a `tasks/` subtree. For example, copy the verified task directories into `/path/to/harbor-suite/tasks/` while preserving their content; then instantiate the experimental interface with:

```python
from trl.experimental.harbor import HarborSpec; spec = HarborSpec("/path/to/harbor-suite", agent="bash", num_tasks=10)
```

These are API examples, not claims that either loader or a training run was exercised in this preparation. `HarborSpec` is experimental; accessing its training dataset or running environments is a separate integration check, and training with `GRPOTrainer` or another trainer is not established by pack verification. Hub publication, a Hub repository ID, remote loading, model training, and external evaluation remain untested. Docker execution results below apply only to the stated local environment, task snapshots and run date; image builds and execution can depend on platform and daemon state. No Hugging Face upload is performed by these examples.

## SQL vertical dataset layout

The separate [SQL vertical dataset](../datasets/honestenv-sql-vertical/README.md) is locally prepared and not published. Its deterministic build combines the 50-task factory pack with five pilot tasks treated as exposed: developed and reviewed inside this project; no separate exposure log exists for the pilot pack; only family-held-out factory tasks enter eval. The local `experiments/w27/run.py` builds the rows, loads the dataset directory with Hugging Face Datasets, and reconstructs five seeded sampled rows for static task checks. See [the run record](../experiments/w27/RESULTS.md) for versions and results.

Before publication, an owner must approve the release, create the Hub repository, and run `hf upload` with the intended repository and files. After upload, verify with `load_dataset("<repo id>")` and review the actual remote splits and fields. None of these publication steps has been performed.
