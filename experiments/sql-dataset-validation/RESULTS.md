# Local SQL dataset validation

Run on 2026-11-29 in an independent Python 3.12 venv with `datasets==5.2.0` and `trl==1.19.0`. The existing Harbor 0.27.0 environment supplies the static-check executable and dependencies; no Hub upload was performed. Set `HARBOR_VENV` to the existing environment, `DATASET_VENV` to the new environment path, and `MOUNTABLE_TMPDIR` to a suitable temporary directory before running the commands.

```sh
"$HARBOR_VENV"/bin/python -m venv "$DATASET_VENV"
"$DATASET_VENV"/bin/pip install datasets trl
PATH="$HARBOR_VENV"/bin:$PATH PYTHONPATH="$HARBOR_VENV"/lib/python3.12/site-packages TMPDIR="$MOUNTABLE_TMPDIR" "$DATASET_VENV"/bin/python experiments/sql-dataset-validation/run.py
```

Selected output (exit 0):

```text
datasets version: 5.2.0
train: rows=45 columns=['id', 'source', 'split', 'family_id', 'template', 'parameters_sha256', 'instruction', 'task_toml', 'files'] first_id=17-0
eval: rows=10 columns=['id', 'source', 'split', 'family_id', 'template', 'parameters_sha256', 'instruction', 'task_toml', 'files'] first_id=17-11
roundtrip: 17-47 PASS
roundtrip: 17-36 PASS
roundtrip: 17-42 PASS
roundtrip: 17-28 PASS
roundtrip: 17-33 PASS
byte-identical roundtrip: 55/55 PASS
trl version: 1.19.0
HarborSpec signature: (dataset: 'str', *, agent: 'str | type[HarborEnv]' = 'bash', environment_type: 'str' = 'docker', num_tasks: 'int | None' = None, indices: 'list[int] | None' = None, include_metadata: 'bool' = True) -> 'None'
HarborSpec: importable; constructor accepts (path, agent='bash', num_tasks=1); it does not validate the task directory at construction; no environment or training executed
```

The `trl.experimental.harbor.HarborSpec` constructor accepts `(path, agent="bash", num_tasks=1)` but does not validate the task directory at construction. No environment or training was executed.
