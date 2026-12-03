# Compatibility matrix

Update this matrix when dependencies or CI coverage change. Documented capabilities are not necessarily verified across every version or platform.

| Dimension | Status and scope | Evidence |
| --- | --- | --- |
| Python | verified in CI: 3.12; documented: 3.12 or newer | [CI](../.github/workflows/ci.yml), [package metadata](../pyproject.toml) |
| Operating system | verified in CI: Ubuntu; unknown: other platforms. Run the unit suite and runtime checks to validate them | [CI](../.github/workflows/ci.yml) |
| Container runtime | documented: Docker via `DOCKER_HOST`; unknown: Podman compatibility. Test its Docker API compatibility and runtime checks | [runner](../src/honestenv/runner.py), [audit](audit.md) |
| Harbor | documented: >=0.27.0 and <1.0; unknown: compatibility of every release below 1.0. CI installs the project, upgrades Harbor and runs unit tests in a non-blocking latest task; inspect its installed version and results to validate a release | [package metadata](../pyproject.toml), [CI](../.github/workflows/ci.yml) |
| Task format | documented: `task.toml` schema 1.4 and `tests/` verifier layout | [example task](../tasks/reservation-window), [schema gate](../src/honestenv/gates/schema.py) |
| Separate verifier | documented: in separate mode, DockerRunner starts a verifier from the agent environment image for every case, transfers `/app` after the solve script and copies tests; Harbor falls back to the task's `environment/` when no verifier image or `tests/Dockerfile` or `docker-compose.yaml` is specified, but uses the specified verifier image or files when present | [runner](../src/honestenv/runner.py), [issue #70](https://github.com/EZfan/honestenv/issues/70) |
| Model backend | documented: OpenAI-compatible `/chat/completions` endpoint | [trials](../src/honestenv/trials.py) |
| Dataset | documented: [D11PMINDER/honestenv-sql-vertical](https://huggingface.co/datasets/D11PMINDER/honestenv-sql-vertical) | [dataset guide](hf-dataset.md) |
| OpenEnv | documented: preview support and limitations | [OpenEnv preview](factory-openenv-preview.md) |
| Audit plugin contract | version 1: `cases(package) -> Iterable[Case]`; fields `name`, `kind`, `label`, `label_basis`, `setup`, `details`; labels `must-reject`, `must-accept`, `unknown`, `generation-failed`; statuses `checked`, `generation-failed`, `budget-skipped`, `timeout`, `error`; `run_case(runner, package, case, tag, timeout, repeats, deadline, network)`. Removing, renaming or changing the meaning of any of these requires a contract-version increment and a changelog entry describing the migration. Adding an optional field or a label does not require an increment. | [Plugin guide](audit.md#plugins), [contract tests](../tests/test_plugins.py) |
