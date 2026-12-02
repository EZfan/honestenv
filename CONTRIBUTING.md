# Contributing

Use Python 3.12 or newer. Create a virtual environment, install the project, and run the unit tests:

```sh
python3.12 -m venv .venv
.venv/bin/python -m ensurepip
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests
```

See the [compatibility matrix](docs/compatibility.md) for supported environments. Docker and Docker Compose are required for full checks.

## Checks before submitting

Run `honestenv check tasks/reservation-window` to check one task and `honestenv test-gates` to check all tasks. Add `--static-only` to either command for static checks. Run `honestenv verify-pack DATASET_DIR` to verify a dataset manifest and its tasks.

## Add a task

Add a directory under `tasks/` using Harbor schema 1.4. Use [reservation-window](tasks/reservation-window) as an example for the configuration, instructions, environment, solution, and verifier. A task must pass the full gates before packing. For a passing task, run `honestenv pack TASK_DIR --into DATASET_DIR`, then check the task with `honestenv check TASK_DIR`, run `honestenv test-gates`, and run `honestenv verify-pack DATASET_DIR`. Follow the [pack versioning rules](docs/pack-versioning.md).

## Report reproducible findings

Include the task and exact command, expected and observed results, versions, and the retained evidence pack where applicable. The pack contains the task snapshot, report, replay metadata, and captured output. Include replay results and audit output when relevant; see [evidence and replay](docs/evidence-replay.md) and [audit](docs/audit.md). Inspect artifacts for secrets before sharing.

## Pull requests

Write issues and pull requests in English. Pull requests are squash merged. Add a changelog entry with a link to the pull request. Public documents are checked by `tests/test_docs_public.py`: omit machine-specific paths, internal identifiers, and coordination history.
