---
license: apache-2.0
language: [en]
size_categories:
  - n<1K
tags:
  - harbor
  - agent-evaluation
  - sql
pretty_name: honestenv SQL vertical tasks
configs:
  - config_name: default
    data_files:
      - split: train
        path: data/train.jsonl
      - split: eval
        path: data/eval.jsonl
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

Each row contains only the file paths present in its task.

## Source and splits

The train split contains 45 tasks and the eval split contains 10. The `vertical_sql_factory` pack supplied 50 template-generated tasks using seed 17. The factory assigned whole families to splits: 40 tasks to train and 10 to eval. The `vertical_sql_pilot` pack (revision 0.5.2) supplied five train tasks. Treat all five pilot tasks as exposed because they were developed and reviewed without a separate exposure log. The factory exposure log is in `packs/vertical_sql_factory/lineage.json` in the source repository; it currently contains `exposure_log: []`.

## Load the data

```python
from datasets import load_dataset

dataset = load_dataset("D11PMINDER/honestenv-sql-vertical")
print({split: len(rows) for split, rows in dataset.items()})
# {'train': 45, 'eval': 10}
```

To load local JSONL files, run the following from the dataset directory or adjust the paths:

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

## Run and verify tasks

Reconstruct a task directory from its `instruction`, `task_toml` and `files` entries. Decode values prefixed with `base64:` before writing binary files. Then run:

```sh
honestenv check /path/to/task --static-only
honestenv check /path/to/task
```

The full check runs the reference solution and an empty agent through Harbor. It requires Docker and Harbor. A static check does not execute either candidate.

## Changes and retractions

The source packs record task hashes and revisions in `FREEZE.json`. A retracted task remains in its source pack but is omitted from a new dataset build. Rebuild with `python datasets/honestenv-sql-vertical/build.py` after recording a retraction. Published revisions may change task counts; retain a revision identifier when reporting results.

## Limitations

The factory uses two SQL templates. Difficulty has been tested with one local model only; see the [calibration report](https://github.com/EZfan/honestenv/blob/main/docs/difficulty-calibration.md). All five pilot tasks passed 3/3 trials under the recorded protocol, exceeding the hard-label admission threshold of 2/3. Revision 0.5.1 removes their `hard` labels without assigning replacement difficulty labels and generalizes their Docker socket instructions. Revision 0.5.2 updates only the script path in audit notes; task content is unchanged. These results do not establish performance across models. The dataset does not establish general software engineering performance.

## License

Apache-2.0.
