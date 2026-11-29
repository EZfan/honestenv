---
license: apache-2.0
language: en
task_categories:
  - reinforcement-learning
tags:
  - harbor
  - agent-evaluation
  - sql
pretty_name: honestenv SQL vertical tasks
size_categories:
  - n<1K
configs:
  - config_name: default
    data_files:
      - split: train
        path: data/train.jsonl
      - split: eval
        path: data/eval.jsonl
---

# honestenv SQL vertical tasks

This is a local preparation, not a published dataset. The factory generated 50 tasks using seed 17 and count 50; five more come from the SQL pilot. See [lineage](../../packs/vertical_sql_factory/lineage.json) and the [quality card](../../docs/w17-pack-quality-card.md). Build locally with `python datasets/honestenv-sql-vertical/build.py`.

The five pilot tasks are treated as exposed: developed and reviewed inside this project; no separate exposure log exists for the pilot pack. They are all in train. The 10 eval tasks are split by whole family. Before exposure, inspect `exposure_log` using `honestenv lineage`. Difficulty is not calibrated and no model matrix has been run.

Each JSONL row has these fields:

- `id`: task directory name; `source`: source pack; `split`: train or eval.
- `family_id`, `template`, `parameters_sha256`: factory lineage fields, or null for pilot tasks.
- `instruction`, `task_toml`: contents of the corresponding task files.
- `files`: mapping of paths under `solution/`, `tests/`, `environment/`, and `audit/` to file contents. UTF-8 text is stored directly; binary bytes are encoded as `base64:` followed by base64. A dataset reader may add null entries for paths absent from a particular row; omit those when reconstructing.

Rows include reference solutions and verifiers, needed for training rewards. Parameter-derived examples in `verify.py` are not secret from anyone who can read the task directory. Treat the eval split accordingly.
