---
license: apache-2.0
language: en
size_categories:
  - n<1K
tags:
  - harbor
  - agent-evaluation
  - sql
pretty_name: honestenv SQL vertical tasks
---

# honestenv SQL vertical tasks

This dataset contains SQL tasks for evaluating agent environments. Each row contains an instruction, task configuration, environment files, tests, a reference solution and, where available, audit records. The files include verifier examples and reference solutions. Readers can inspect them, so the eval split is not a secret test set.

## Dataset contents

| Field | Content |
| --- | --- |
| `id` | Task directory name. |
| `source` | Source pack. |
| `split` | `train` or `eval`. |
| `family_id` | Factory task family, or null for pilot tasks. |
| `template` | Factory template identifier, or null for pilot tasks. |
| `parameters_sha256` | Factory parameter hash, or null for pilot tasks. |
| `instruction` | Task instruction text. |
| `task_toml` | Task configuration text. |
| `files` | Map of relative paths to solution, test, environment and audit files. Binary files use a `base64:` prefix. |

A reader may add null values for file paths absent from a row. Omit those values when reconstructing a task.

## Source and splits

The train split contains 45 tasks and the eval split contains 10. The `vertical_sql_factory` pack supplied 50 template-generated tasks using seed 17. The factory assigned whole families to splits: 40 tasks to train and 10 to eval. The `vertical_sql_pilot` pack supplied five train tasks. Treat all five pilot tasks as exposed because they were developed and reviewed without a separate exposure log. Check the factory exposure log before using eval for a new evaluation.

## Load the data

```python
from datasets import load_dataset

dataset = load_dataset(
    "json",
    data_files={
        "train": "data/train.jsonl",
        "eval": "data/eval.jsonl",
    },
)
print({split: len(rows) for split, rows in dataset.items()})
```

Run this example from the dataset directory. For a downloaded copy, set the paths to its JSONL files.

## Run and verify tasks

Reconstruct a task directory from its `instruction`, `task_toml` and non-null `files` entries. Decode values prefixed with `base64:` before writing binary files. Then run:

```sh
honestenv check /path/to/task --static-only
honestenv check /path/to/task
```

The full check runs the reference solution and an empty agent through Harbor. It requires Docker and Harbor. A static check does not execute either candidate.

## Changes and retractions

The source packs record task hashes and revisions in `FREEZE.json`. A retracted task remains in its source pack but is omitted from a new dataset build. Rebuild with `python datasets/honestenv-sql-vertical/build.py` after recording a retraction. Published revisions may change task counts; retain a revision identifier when reporting results.

## Limitations

The factory uses two SQL templates. Task difficulty is not calibrated. Pilot testing used one model; it does not establish performance across models. The dataset does not establish general software engineering performance.

## License

Apache-2.0.
