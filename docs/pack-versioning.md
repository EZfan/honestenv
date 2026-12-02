# Pack versioning and retraction

Evaluation results need a binding to the task content and pack version. A freeze records file hashes; revisions document corrections, and retraction marks a task without deleting its files.

```sh
honestenv freeze packs/vertical_sql_factory --version 1.0.0 --date 2026-11-29
honestenv verify-freeze packs/vertical_sql_factory
honestenv freeze packs/vertical_sql_factory --revise --reason "Correct the verifier" --version 1.0.1 --date 2026-11-30
honestenv retract packs/vertical_sql_factory TASK_ID --reason "Invalid task" --date 2026-11-30
```

`FREEZE.json` has schema version `schema`, pack directory name `pack`, `version`, `frozen_on`, `honestenv_version`, and `generator` provenance (or null). `tasks` maps task IDs to hashes of their canonical file-hash maps; `files` maps `<task-id>/<task-relative-path>` to SHA-256 hashes. `.DS_Store`, `__pycache__` contents and `*.pyc` files are excluded. `revisions` records each new and previous version, date, reason and changed task IDs; `retracted` records task ID, date and reason. Dates default to today and can be supplied for reproducibility. New and revised manifests record `quality_profile` (name, version and digest); older manifests without this field remain valid.

`honestenv record-exposure` appends the timestamp (`at`), split, actor and note to `exposure_log` in `lineage.json`. Exposure of `eval` or `all` means the hold-out status of the eval split is no longer intact and prints a warning. `honestenv lineage` reports the exposure count and recent recorded exposures by default, but omits them with `--json`.

```sh
honestenv record-exposure path/to/pack --split eval --actor reviewer --note "Reviewed the eval split"
```

Verify before using a pack. If task files change, verification reports the differences and another freeze requires `--revise`, a reason and a new version. Retraction is recorded once per task and does not remove files. The SQL dataset builder skips retracted tasks and reports them to stderr.

Trial records include `task_digest`, a SHA-256 of the canonical JSON file-hash map, and `pack_version`, or null when the parent pack is not frozen. Resume rejects differing configuration other than the trial count and the working-directory-relative task path. A freeze covers task directories in the pack only; datasets and blog content are outside its scope. Retractions remain in the pack and must be honored by consumers; the SQL dataset builder does so.

Datasets created by `honestenv pack` have a separate `dataset-manifest.json` recording the checked content and check provenance. See the [CLI reference](../README.md#cli-reference) for its fields and verification limits.
