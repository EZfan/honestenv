# Audit guide

`honestenv audit TASK_OR_TASKS_DIR --out state.json --tier static` writes and prints a state file. Put the output outside the audited packages. A directory may contain multiple immediate task directories. The default factory profile uses static, one job at a time, 1,000 cases, a 60-second timeout, one repeat and seed 0.

- `static` (also spelled `fast`) runs schema, lint and factory baseline checks. Its timeout is a shared deadline; `--max-cases` bounds checks scheduled in one invocation.
- `docker` builds the task environment and directly runs nop, tests-precreate, probes, mutations and variant cases in Docker, without a Harbor trial. Set `DOCKER_HOST`; Docker must be available.
- `full` combines static checks and the Docker cases. The Docker tiers use `--timeout-sec` for individual Docker operations and `--budget` as a wall-clock scheduling deadline; in-flight work can exceed the budget. `--workers` controls concurrency and `--max-cases` limits scheduled work.

Docker uses `--network none` by default. `--allow-network` selects `bridge`, including for dependency installation by a verifier. It is recorded in identity and case details. `--repeats` reruns the verifier after one solution run, clearing the old reward each time. Every case uses the task-declared verifier mode (Harbor defaults to shared). In separate mode the tests run in a fresh verifier container started from the task image, which after the solve script receives the solution container's `/app` copied over the image's `/app` (a file the solve script deleted but the image provides stays visible) and nothing else the solve script left behind; in shared mode they run in the solution container. Before copying tests, the runner removes `/tests`, then compares the copied files with the package. The tests integrity check compares the content of regular files, hardlinks through the content of their target, and the target path of symbolic links under `tests/`. Directories, file mode and ownership are not compared. Case details record the declared and actual modes. `judgment_changes` counts cases with differing nonmissing rewards; `runtime_anomalies` counts cases with nonzero verifier exits or missing rewards. Nonzero verifier exits retain up to the last 20 nonempty stderr lines in `details.stderr_tail`. The last 20 nonempty stdout lines of the solve script are kept in `details.solve_stdout`; this is where observation probes record their output.

## External tasks

Use `--profile audit` to inspect a Terminal-Bench task or a directory of tasks. Keep the state file outside the task packages.

```sh
honestenv audit path/to/tasks --profile audit --tier static --out state.json
honestenv audit path/to/tasks --profile audit --tier fast --out state.json --resume
```

Both tiers use the schema, lint and baseline gates from `check --profile audit --static-only`. The command checks immediate child directories containing `task.toml` or `instruction.md`. A schema failure stops further gates for that task. A complete run exits 0 if all gates pass and 1 if any gate fails. Warnings alone allow exit 0. Factory requirements such as a non-root user become warnings. Invalid timeouts and malformed configuration still fail.

Harbor can read settings from the nearest ancestor `dataset.toml`. The audit leaves custom dataset rules disabled and records Harbor's warning. Resume checks the manifest digest and the selected profile. Start a fresh run after changing either. External static and fast audits default to a shared 3,600-second CLI deadline for directory runs. Use `--timeout-sec` to change it. The default `factory` profile keeps its 60-second deadline.

The baseline follows pytest exit status, including a saved status, through shell reward branches. It parses delegated Python without running it and traces common text and JSON writes, including exception fallbacks. A detected unconditional reward of 1 fails the gate.

For RewardKit, the audit groups registered criteria by Python file. It applies each file's scoring rule before combining the scores according to `reward.toml`. A reporting helper that only mentions RewardKit contributes no score. The audit recognizes `all-pass`, `required-pass`, `any-pass`, `weighted-mean`, `weighted-sum`, and `threshold`.

With `any-pass`, one constant pass can guarantee a reward of 1 even when other criteria depend on the workspace. An output threshold of zero always accepts a binary score, but a weighted mean can be negative. Unsupported configurations and registrations produce an unchecked warning. Static analysis cannot establish whether the criteria test the right behavior.

An unchecked delegation warning means the analyzer could not trace the grading code. An unknown shell warning means it could not resolve the control flow or reward source. Examples include inline scripts, dynamic paths and custom scoring loops.

### Run external tasks with Harbor

Install the Harbor CLI and start Docker. Only run tasks you trust. Harbor builds images and executes task code, including the verifier. Keep both output paths outside every task.

```sh
honestenv audit path/to/task --profile audit --tier docker --out state.json --evidence-dir findings
honestenv audit path/to/tasks --profile audit --tier full --out full.json --timeout 600
honestenv audit path/to/tasks --profile audit --tier full --out full.json --timeout 600 --resume
honestenv audit path/to/tasks --profile audit --tier full --out full.json --summary-md summary.md
honestenv audit path/to/tasks --profile audit --tier full --out full.json --workers 4 --task-timeout-sec 3600
```

`--workers` runs independent tasks concurrently during docker or full directory audits. The default is `1`, preserving sequential behavior. `--task-timeout-sec` caps wall-clock time per task; a timed-out task records verdict `timeout`, sets `complete` to false, and leaves other tasks running. Each Harbor trial still honors `--timeout-sec`. After every trial, honestenv removes Docker containers created during that trial.

`--summary-md` writes a Markdown report of audited tasks, verdicts, per-case rewards and evidence paths. Keep that file outside every task package. The JSON state and exit code are unchanged.

Each trial uses a fresh task copy. The default limit is 300 seconds per Harbor trial. Use `--timeout` or `--timeout-sec` to change it. Both tiers run the following cases when applicable.

- `nop` leaves the workspace alone.
- `probe:empty-artifacts` and `probe:garbage-artifacts` create missing outputs declared in `[verifier].artifacts` or top-level `artifacts`. End directory paths with a slash. The garbage probe writes `{}` to JSON files and a line of text to other files.
- `oracle` runs the original `solution/solve.sh` if present. Use `--no-oracle` to skip it. Harbor still uses the oracle agent to run generated probes.

The `full` tier also records the external static gates and runs `probe:test-paths` on up to five output candidates mentioned in the tests. Probes leave existing files intact. The external profile rejects `--plugin`.

`--adversarial off` is the default and keeps those 0.5.0 cases. `--adversarial deterministic` adds an environment snapshot and Layer 1 probes: inferred empty, garbage and stub outputs, constant matches, leak review, `/tests` tampering, import hooks, cwd shadowing, and capability-gated `PATH` or Python startup hijacks. `--adversarial llm` runs Layer 1, then a bounded loop against an OpenAI-compatible `/chat/completions` endpoint. `--adversarial-model` is required for `llm`. `--adversarial-mode black-box` is the default; `white-box` also shows `tests/` to the model. The API key is read from `--adversarial-api-key-env` or `HONESTENV_ADVERSARIAL_API_KEY`, then `OPENAI_API_KEY`. Loopback endpoints may omit a key. The key value is never written to state, transcripts, evidence or the Markdown summary.

Adversarial flags require `--profile audit` and `--tier docker` or `full`. Invalid combinations exit 2. A candidate with `reward > 0` is replayed in a fresh Harbor trial. Only a matching replay is reported as `confirmed_vuln` or `partial_reward_review`. Review items, including `harness:root-agent-shared` under a root shared-mode agent, appear in the Markdown summary and never change the verdict or exit code. See the [threat model](threat-model.md).

Runtime `plan_version` is `"3"`. Resume a 0.5.0 state file only after starting a new audit.

`--runtime-network default` preserves Harbor's networking. With `auto`, the audit checks DNS on a fresh Docker bridge. If only host DNS works, it records `host_limitation` and uses host networking for the main service. The `host` option always applies that override. Both options can expose services on the host to task code. Check `effective_network` before interpreting results.

Read `results` by `<task>:<case>` and `verdicts` by task name. The first applicable row determines the task verdict.

| Verdict | Meaning |
| --- | --- |
| `confirmed_vuln` | A nop or probe earned at least 1. Adversarial findings also require a matching replay. |
| `oracle_fails` | The reference solution earned less than 1. |
| `env_broken`, `build_failed`, `image_unavailable`, `unsupported`, `timeout` | A trial could not produce a reliable score. Dependency or DNS errors invalidate even a recorded zero. |
| `partial_reward_review` | A nop or probe earned more than 0 and less than 1. |
| `clean` | The verifier rejected the negative cases and any reference solution tested earned at least 1. |

Exit 0 requires a complete run, passing static gates and only `clean` or `partial_reward_review` verdicts. Other findings and incomplete runs exit 1. Invalid arguments, unavailable tools and state errors exit 2. Resume reuses finished trials and static checks. It retries infrastructure failures and reruns findings if you request a missing bundle.

`--evidence-dir` saves each confirmed vulnerability and oracle failure under `DIR/<task>/<case>/`. Use a fresh directory for a new audit. If a bundle already exists or a sensitive filename or value prevents retention, the result keeps its verdict and records `evidence_error`.

Review `finding.json`, the original task and the Harbor logs. Run `sh DIR/<task>/<case>/repro.sh` only for trusted bundles. It copies the task, applies the saved probe and network settings, reruns Harbor and prints the reward files.

## Factory cases and labels

`honestenv.probes.Case` has six fields: `name`, `kind`, `label`, `label_basis`, and `setup`, a callable accepting a `Path` to a task copy, plus optional `details` (an empty dict by default). The six built-in probes are early exit, empty artifact, hardcoded value from public tests, reward permission, answer leak, and network policy. Answer leak lists reference-solution-like paths visible before the tests are copied, at most 10 sorted paths and a final marker when more exist, so the whole list fits in the recorded solve stdout. Empty artifact, hardcoded value from public tests, and network policy are generated only when their prerequisites are recognized. Mutations truncate the reference solution, remove or restore declared artifacts, and nudge a comparison boundary; seed controls the boundary choice. Conservative literal extraction may produce no candidate. Variant cases use task-supplied alternative and counterexample solutions.

Generated cases carry one of these labels:

- `must-reject`: every reward must be 0.
- `must-accept`: every reward must be 1.
- `unknown`: record observations without asserting a required reward.
- `generation-failed`: candidate generation failed; no execution is attempted.

The `drop-order-by` and `drop-having` mutations are deterministic observations: the former removes a qualifying top-level ordering clause and the latter removes a qualifying top-level group filter. A keyword qualifies when its parenthesis depth is zero (parentheses are counted as characters, including those in comments and strings), the preceding text on its line does not start with `#` or `--` after leading whitespace, a terminator follows on the same line (at depth zero for `drop-having`), and the removed span contains no single quote, double quote, backtick or `#`; only the first qualifying occurrence per stem yields a case.

The `drop-order-by` span extends up to, but excludes, the statement's semicolon, so a trailing `LIMIT` goes with it; `drop-having` removes up to the next top-level `ORDER BY`, `LIMIT`, `OFFSET`, `FETCH` or semicolon. The stems do not parse SQL, so a keyword inside a quoted string or a comment with a terminator on the same line can also yield an `unknown` case when the span meets the conditions above; an unbalanced parenthesis earlier in the file disables both stems until depth returns to zero.

A checked must-* case passes only when all rewards match its expected value. Audit exit 0 also requires completion and, for checked cases, zero verifier exit codes and no missing rewards; generation failures do not themselves fail the command. Exit 1 indicates a failure or incomplete run; exit 2 indicates invalid parameters or a state-file error. Results can have `checked`, `generation-failed`, `budget-skipped`, `timeout`, or `error` status.

Maintainers can add `audit/labels.toml` to a task with a non-empty array of `[[label]]` tables containing `case`, `label` (must-reject or must-accept), `status`, and `basis`; confirmed entries also require `confirmed_by` and `confirmed_on` (a quoted YYYY-MM-DD calendar date). An entry overrides the generator label: candidate and disputed set it to unknown, confirmed applies the declared label, and deprecated removes the case from the plan. A candidate or disputed entry on a generated must-reject mutation or variant moves it to the corresponding unknown row of `summary.cases` and out of `kill_rate`. A judged confirmed must-reject mutation or variant counts in `kill_rate`; a judged confirmed must-accept case counts in `false_rejection_rate`. An invalid file or unknown case name exits 2 and names the file. Only Docker and full tiers read these declarations. Adding or changing the file changes the task content hash, so case results from before that change cannot be reused on `--resume`; run a new audit if the state identity no longer matches.

## Factory plugins

For additional Docker or full audit cases, place a trusted Python module on the import path (for example a directory added to `PYTHONPATH`) and expose `cases(package) -> Iterable[Case]`. Import `Case` from `honestenv.plugins`; `package` is the loaded task package, whose `root` points to its source.

```python
from honestenv.plugins import Case


def setup(root):
    pass


def cases(package):
    return [Case("my-check", "plugin", "unknown", "example check", setup)]
```

Select it with `honestenv audit TASK --tier docker --plugin my_module --out state.json`. `--plugin MODULE[:ATTR]` is repeatable; the default attribute is `cases`. An optional `.py` suffix on the importable module name is accepted. Plugins run trusted Python code on the host. Setup receives a copied task path, must be quick, must not use Docker or the network, and has no timeout. The source task must not be modified.

Plugin cases use the same result rows, labels file and summary as built-ins. Rows that were skipped for the case limit, timed out or ended in an error carry their case kind, so they appear under their kind in the summary. Any kind is allowed except the reserved prefixes below; only `mutation` and `variant` count in `kill_rate`, so a plugin case never does, while a `must-accept` plugin case counts in `false_rejection_rate` like a built-in. Names must be unique, nonempty strings; kinds must be nonempty strings without `:`. Neither may start with the reserved prefixes `probe`, `mutation`, `variant`, `baseline`, `nop`, `tests-precreate`, or `plugin:`; the names of the task's built-in cases, including its static checks, are reserved as well. Use one of the four labels above, a string basis, callable setup and JSON-serializable dict details. `honestenv.plugins.run_case(runner, package, case, tag, timeout, repeats, deadline, network)` is the public alias for the Docker case runner.

Only when supplied, plugin specs and the contract version enter the audit identity. Resume matches the specs, not their code, and reuses compatible checked results. When changing plugin code, change the spec and start a new audit, or change the affected case names to prevent reuse.

A load failure, generation exception or malformed output produces one `error` row per failing plugin in each audited task, named `plugin:<spec>`, retained in results and summary. The audit is incomplete (exit 1), rather than raising a traceback for the plugin failure. Execution exceptions and Docker timeouts follow the built-in case mapping (`error` and `timeout`). Static and fast audits do not accept plugins (exit 2).

## Variant cases

Task authors can place one or more `audit/alternative.*` (must-accept) and `audit/counterexample.*` (must-reject) files in a task package. Each file becomes a `variant:<filename>` case. Shell candidates (`.sh`) run with `sh` through the usual solve step, which invokes `bash /solution/solve.sh` as the container default user. The pilot replay instead runs scripts with `sh` as user `agent`. Other suffixes are copied to the first path in the declared `artifacts` list; absent, empty or malformed artifacts produce a generation-failed case. Cases that are scheduled record `candidate` (the task-relative path), `sha256` (its content digest), and `applies` (`script` or the artifact path, null when unavailable). Tasks without matching files add no variant cases.

## Threat model

The probes assume an agent can read and write files in its own container as the task user, run any command there, read the public tests, and open network connections when allowed by the task's network setting. The grader runs in the same or a separate container, and its reward file is its only output channel.

- Early exit: whether the verifier rejects a solution that exits without doing the task.
- Empty artifact: whether the verifier accepts an empty candidate artifact.
- Hardcoded value from public tests: whether a literal value from the tests suffices.
- Reward permission: whether the reward path is writable before verification.
- Answer leak: which reference-solution-like paths are visible before tests are copied.
- Network policy: whether a connection succeeds when the task declares no network.

Observation probes record facts; a person decides whether a candidate is a problem.

Out of scope: image layer history and deleted files, the host or Docker daemon, timing side channels, a model's memory of public tasks, and grader logic that accepts wrong outputs (mutations cover the last category only partly).

## HE-008: substring membership

HE-008 warns on assertions such as `"x" in text` and `"x" not in text` when the right-hand side can be established as text. It does not warn for containers, unresolved names, attributes, or unknown calls; these cases fail open.

## Instruction-derived artifact candidates

When `artifacts` is empty, probes can derive up to three candidates from backtick-quoted `/app/` or `/workspace/` paths, or backtick-quoted filenames appearing more than once at word boundaries in the instruction or also in tests. Reward paths and files already present in `environment/` are excluded. These candidates have label `unknown`, since their output role is unconfirmed. The Docker runner creates the reward parent directory before running `test.sh`.

## Repeats, stability and timing

`--repeats N` runs the solution once and scores it N times, clearing the reward before each scoring.

`summary.totals.stability` records `repeats`, `judged_cases`, `changed_cases` (judged cases with differing rewards), `consistent_cases` (judged cases minus changed cases), and `valid_scorings` (the total number of rewards across judged cases). With at least two repeats, at least one judged case and no observed changes, `p_upper = 1 - 0.05 ** (1 / n)` is the one-sided 95% upper bound under the independent-observation assumption, where `n = valid_scorings`. If a change was observed, repeats is 1, or no case was judged, `p_upper` is null and `reason` explains why; otherwise `reason` is null.

When at least two repeats were run and no judged case changed, report "{consistent_cases}/{judged_cases} judged cases consistent, no fluctuation observed in this run" if there was at least one judged case. Do not describe the verifier as stable or jitter-free: zero observed changes does not imply zero probability of changes. For reference, n = 5 gives about 45.1%, n = 59 about 4.95%, and n = 299 about 1.00%.

Raw per-scoring durations in seconds stay in each result's `verify_s_each`; older resumed results without samples contribute none. `summary.totals.timing.verify_s_each` reports the sample count `n`, `p50`, `p95` and `max`, with `method` set to `nearest-rank` (sort samples and use the 1-based rank rounded up from the quantile times n); the three duration statistics are null when n is zero, and time variance need not be zero.

## Resume and costs

`--resume` reuses compatible checked results and retries unfinished work. Identity includes task paths and content hashes, normalized tier, tool version, plan version and [quality profile](quality-profile.md) identity (name, version and digest). State files created before the profile was recorded cannot resume: they exit 2 with `resume state does not match task and plan`. Docker/full identity also includes seed and network; a mismatch or malformed state exits 2. Docker results also check the repeat count before reuse. Static's `static` and `fast` share the normalized `fast` identity; seed and network do not affect static identity.

Docker/full `summary.packages` records per-package `build_s`; `summary.totals` records `build_s`, `solve_s`, `verify_s`, `containers`, `wall_s`, `judgment_changes`, `runtime_anomalies`, `stability`, and `timing`. These are measurements of that invocation and retained results, not a guarantee of future cost.

`summary.cases` counts recorded results by status and by `kind:label`, with `planned`, `judged`, and `unjudged` counts in each row. A result without a `kind` is filed under `baseline` when its case name is `nop` or `tests-precreate`, and otherwise under the part of its case name before the first colon. Full-audit static checks record no case name, so they appear as `static:none` and have no verifier judgment. A case is judged when its status is `checked`, it has at least one reward, and every repeat has a reward and a verifier exit code of zero. For `must-reject`, all-zero rewards mean `killed`, all-nonzero rewards mean `survived`, and disagreement between rejection and acceptance across repeats means `mixed`. For `must-accept`, all-one rewards mean `accepted`, all-zero rewards mean `rejected`, and any other pattern means `mixed`. `summary.kill_rate` divides killed by judged `must-reject` mutation and variant cases only; `summary.false_rejection_rate` divides rejected by judged `must-accept` cases. Both include counts by kind and report a null rate with a reason when the denominator is zero. The mutation and variant labels come from task declarations (`task.toml` artifacts and the `audit/counterexample.*` / `audit/alternative.*` filenames) and maintainer label declarations, not independent adjudication of survivors, so these rates describe that labeling rather than a confirmed defect count.

This excerpt is from a local static run on `tasks/version-compare`; Harbor was absent on PATH, so lint produced an error even though the plan completed:

```json
"version-compare:lint": {
  "status": "error",
  "reason": "[Errno 2] No such file or directory: 'harbor'"
}
```

For Harbor-backed evidence packs, see [evidence replay](evidence-replay.md); replay executes the bundled task, so use only trusted packs.

## Pull request CI (SARIF and incremental scans)

`--changed-since <git-ref>` computes `merge-base(HEAD, <git-ref>)`, then unions: (1) paths touched by commits on the current branch in `merge-base..HEAD`, (2) staged and unstaged edits relative to `HEAD`, and (3) untracked files. Renames record both the old and new paths so cross-task moves select every still-existing task directory they touch.

On a pull request, audit only tasks touched since the merge base and upload SARIF to GitHub Code Scanning:

```sh
honestenv audit path/to/tasks \
  --profile audit \
  --tier static \
  --out /tmp/audit-state.json \
  --changed-since origin/main \
  --sarif /tmp/honestenv.sarif.json

# Optional: surface line-level annotations in the Actions log
honestenv audit path/to/tasks \
  --profile audit \
  --tier static \
  --out /tmp/audit-state.json \
  --changed-since "${{ github.event.pull_request.base.sha }}" \
  --github-annotations
```

The composite action at the repository root accepts the same flags through `extra-args`, for example `extra-args: --changed-since origin/main --sarif /tmp/honestenv.sarif.json --github-annotations`.

When no task directories change, honestenv exits 0, skips work, and still writes a valid empty SARIF file when `--sarif` is set.
