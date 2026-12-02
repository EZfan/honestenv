# Method and results

Measured on main d6f1903 on 2026-12-02

## Summary

honestenv checks Harbor-compatible evaluation tasks before publication. It tests task format, factory policy, and verifier behavior, and records the evidence needed to interpret results.
The checkout contains 10 built-in tasks and 175 tasks across five packs.
All 170 generated tasks passed their archived factory funnels.
The model archive contains 256 trials: 39/46 solves in the calibration baseline, 30/75 in the difficulty study, 120/120 in the multi-rule pack and 15/15 in the pilot.
None of the 40 multi-rule tasks met the difficulty admission threshold under the recorded protocol.
Fresh full audits completed on the version comparison task and SQL pilot.
The measurements below separate static policy failures, verifier rewards, and execution failures.
The trial evidence is conditional on one local model, one prompt and deterministic sampling.
Neither a passing audit nor a passing reference solution establishes that a verifier is correct for every submission.

## Method

### Gates and static rules

`check` runs the schema gate, Harbor lint, and factory baseline policy checks. Schema checks the mandatory task files, parseable task configuration, environment specification and verifier mode.
Lint delegates to Harbor with all checks selected. The factory policy requires pinned images, a separate verifier, restricted network access, non-root execution, sufficient verifier timeout, and reward checks tied to declared artifacts.
Unless called with `--static-only`, `check` also runs Harbor's oracle and nop agents, expecting exactly 1 and 0 respectively.

The static rule families in [baseline.py](../src/honestenv/gates/baseline.py) and [python_verifier.py](../src/honestenv/gates/python_verifier.py) cover:

- HE-003: nondeterministic material in verifier scripts.
- HE-004: weak unanchored artifact matching.
- HE-005: incomplete set comparisons.
- HE-006: output-only or existence-only assertions.
- HE-007: incomplete configuration validation.
- HE-008: substring membership rather than complete-value comparison.

These are conservative heuristics, not a general program analysis. Unsupported syntax, unresolved values and unrecognized forms can fail open: no warning does not imply that the condition is safe.
HE-003 can produce false positives and supports a reasoned inline exemption. See the [factory policy](../README.md#factory-policy) and [audit guide](audit.md).

### Audit and judgments

The static tier (also called fast) runs the three static gates. The Docker tier runs deterministic baselines, probes and mutations in Docker directly, not through Harbor.
The full tier combines both. Cases include nop, tests integrity checks, negative behavior probes, and altered reference solutions. Missing prerequisites can prevent candidate generation.
A must-reject label requires all recorded rewards to be 0; must-accept requires all to be 1. Unknown labels have no expected judgment, and generation-failed cases do not execute.
With repeats, the verifier runs again after one solution execution. The state distinguishes changed rewards from runtime anomalies such as missing rewards and nonzero verifier exits.
The case replay schema separates the expected label from the actual conclusion; an invalid or unmapped reward is an execution error rather than a failed solution.

Audit exit 0 means a complete run with checked labeled cases passing and no missing rewards or nonzero verifier exits.
Exit 1 means failed or incomplete work; exit 2 means invalid parameters or state.
Resume reuses compatible checked results. Identity includes paths, task content hashes, normalized tier, tool version and plan version; Docker also binds seed, network and repeat compatibility.
See [audit](audit.md) and [case schema](case-schema.md) for status, cost and identity definitions.

### Evidence, generation and versioning

`pack` and `verify-pack` create and check hashed task snapshots. `evidence-run` retains selected Harbor cases with a task snapshot, raw reward, report, captured output and replay metadata.
`replay` checks the snapshot hash and reruns the selected case. Compare raw rewards separately; replay success does not imply the expected label matched.
Only replay trusted packs. The secret checks are limited. See [evidence replay](evidence-replay.md), [behavior acceptance](behavior-acceptance.md) and [verifier comparison](verifier-comparison.md).

The factory stages are generate, deduplicate, materialize, static, Docker, stability and split.
Checkpoints preserve stage results, exclusions and timings. Splits are assigned by family and lineage records the generator, seed, task IDs, parameters' digests, structure, exclusions and exposure log.
A freeze binds the pack version to task and file hashes. Verify it before use. Revisions record changed tasks and a reason; retractions retain files but mark tasks for exclusion by consumers.
Trial records bind the task digest and pack version when available. See [pack versioning](pack-versioning.md) and the [factory preview](factory-openenv-preview.md).

### Trials and estimators

A trial sends the instruction and command results to an OpenAI-compatible model, executes its commands under the configured limits, then runs the separate verifier.
`calibrate` reads archived records without executing tasks. A complete record with a valid numeric reward at most 1 is valid; exactly 1 is solved.
For n valid trials of a task and c solves, solve rate is c/n.
pass@k = 1 − C(n−c,k)/C(n,k) estimates the chance of at least one solve among k draws; pass^k = C(c,k)/C(n,k) estimates the chance that all k solve.
C is the binomial coefficient (zero when its upper argument is smaller than k). Both statistics are null for k > n, and both equal c/n at k = 1.
The mean solve rate weights tasks equally, not trials. Dependence between repeated trajectories limits the interpretation of these estimates.

The [calibration guide](calibration.md) defines error classes: timeout, Docker, model-service, cleanup and other, matched in that order.
Missing rewards are excluded separately. Finish counts and wall seconds cover valid trials; token totals cover all records.
All-solved, none-solved, invalid-trials, repeated-commands, turn-limit, verifier-nonzero and few-trials are review leads, not quality verdicts.

## Task inventory

| Source directory | Tasks | Train / eval | Families | Freeze version |
| --- | ---: | ---: | ---: | --- |
| tasks | 10 | not assigned | not recorded | none |
| packs/vertical_sql_factory | 50 | 40 / 10 | 16 | 1.0.0 |
| packs/text_log_factory | 40 | 33 / 7 | 13 | 1.0.0 |
| packs/csv_transform_factory | 40 | 30 / 10 | 13 | 1.0.0 |
| packs/multi_rule_factory | 40 | 32 / 8 | 40 | 1.0.0 |
| packs/vertical_sql_pilot | 5 | not assigned | not recorded | 0.5.2 |

Source: immediate `*/task.toml` files in each directory; pack `lineage.json` and `FREEZE.json` (inventory command below).
The pilot freeze records two revisions; the other frozen packs record none. No freeze records a retraction.
Every generated pack records zero exclusions, zero exposure-log entries and no family spanning train and eval. An empty exposure log does not establish that data were never exposed.

## Measurements

### Model trials

All recorded configurations use the local Qwen3.8-27B-8bit model (the later records describe it as Qwen3.8-27B, MLX 8-bit, served locally).
The common fields are `prompt_version=react-v1`, `temperature=0.0`, `max_turns=30`, `seed=0`, `command_timeout=60`, and `output_chars=4000`. The response limit (`max_tokens`) is 512 tokens except for the difficulty controls at 2048.

| Experiment | Valid / recorded | Solved / valid | Mean solve rate | done | max-turns |
| --- | ---: | ---: | ---: | ---: | ---: |
| calibration-baseline | 46/46 | 39/46 | 81.25% | 38 | 8 |
| difficulty-ladder | 75/75 | 30/75 | 40% | 22 | 53 |
| multi-rule | 120/120 | 120/120 | 100% | 87 | 33 |
| pilot-model-trials | 15/15 | 15/15 | 100% | 11 | 4 |

Source: `experiments/<experiment>/**/trial-*.json` and the `calibrate` commands below. No records were excluded; none had finish `repeated`.
The difficulty row aggregates separate task-directory and reply-budget series, not unique tasks or a single protocol. The archive has no top-level difficulty-ladder RESULTS.md; the results are in the individual study directories.
The multi-rule archive admits 0/40 tasks at solve rate ≤ 2/3. Each task solved 3/3. This is an admission decision under the recorded protocol, not a general difficulty estimate.
Source: [difficulty.json](../experiments/multi-rule/difficulty.json) and [difficulty calibration](difficulty-calibration.md).

| Difficulty series | Reply tokens | Solved / records |
| --- | ---: | ---: |
| rules/records | 512 | 6/18 |
| repair/records | 512 | 17/18 |
| spec/records | 512 | 0/18 |
| rules/records-reply-budget | 2048 | 2/9 |
| repair/records-reply-budget | 2048 | 2/3 |
| repair-c/records | 2048 | 3/9 |

Source: the corresponding directories in `experiments/difficulty-ladder/` and [reply-budget control](../experiments/difficulty-ladder/REPLY-BUDGET.md).
All four selected controls remained admitted after the larger reply budget. None of those replies hit the new limit; seven of eight unsuccessful trials ended in repeated commands or malformed command responses.
The records do not isolate rule count, specification length or file-writing difficulty as a causal factor. The studies vary domains and dependencies, and many trials stalled before writing a solution.

### Pilot replay

| Task | Oracle | Nop | Alternative | Counterexample |
| --- | ---: | ---: | ---: | ---: |
| bounded-topk | 1 | 0 | 1 | 0 |
| dirty-recovery | 1 | 0 | 1 | 0 |
| joined-ledger | 1 | 0 | 1 | 0 |
| precision-window | 1 | 0 | 1 | 0 |
| schema-drift | 1 | 0 | 1 | 0 |

Source: [pilot replay results](../experiments/pilot-replay/RESULTS.md), archived fresh-container execution with the original verifier, not the fresh audit below.

### Upstream Terminal-Bench task checks

Counts refer to the assigned task rows and recorded oracle outcomes, not to the number of candidate attempts.

| Round or shard | Assigned | Dynamic attempts | Oracle 1 | Oracle 0 | No oracle reward |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 | 8 | 1 | 1 | 0 | 0 |
| 5a | 2 | 2 | 2 | 0 | 0 |
| 5b | 3 | 2 | 2 | 0 | 0 |
| 5c | 2 | 2 | 2 | 0 | 0 |
| 6 | 8 | 8 | 7 | 1 | 0 |
| shard 1 | 15 | 14 | 11 | 1 | 2 |
| shard 2 | 15 | 15 | 12 | 0 | 3 |
| shard 3 | 15 | 15 | 9 | 2 | 4 |
| shard 4 | 14 | 14 | 9 | 1 | 4 |
| shard 5 | 14 | 14 | 11 | 0 | 3 |

Source: individual `experiments/terminal-bench-*/REPORT.md` files and retained baseline JSON under `results/` where available.
For shard 2 select `result-r2.json` where present, otherwise `result.json`. The records distinguish reward from process exit; a dash is not a zero.
Round 4 records eight static policy failures and one Harbor oracle/nop baseline (`full-check.json`); the Harbor baseline passed although the overall check failed.
The remaining rounds and shards used direct Docker execution of original verifiers, not the honestenv audit tiers or Harbor trials.
Rounds 4 and 5 overlap. Shard 1 and round 5b each record a skipped task outside the dynamic counts.
The reports distinguish confirmed incorrect required behavior (A) from process-provenance gaps (B) and unconfirmed observations.
The A/B finding counts for shards 1–5 respectively are 5/1, 3/2, 4/1, 1/2 and 4/2. A task can have both kinds of finding. Rounds 4–6 do not assign these grades.
Source: the grade columns of the shard reports and [experiment evidence index](../experiments/README.md).
These checks are a targeted examination, not a random sample of verifier defects.

### Factory funnels

| Factory | Input and passed at every stage | Oracle=1 | Nop=0 | Fixture integrity=0 | Naive=0 |
| --- | ---: | ---: | ---: | ---: | ---: |
| vertical_sql | 50/50 | 100/100 | 100/100 | not run | not run |
| text_log | 40/40 | 80/80 | 80/80 | 80/80 | not run |
| csv_transform | 40/40 | 80/80 | 80/80 | 80/80 | not run |
| multi_rule | 40/40 | 80/80 | 80/80 | 80/80 | 80/80 |

Source: [SQL quality card](sql-pack-quality-card.md), [three-source quality card](factory-scale-quality-card.md), [multi-rule quality card](multi-rule-quality-card.md); SQL `experiments/sql-pack-funnel/checkpoint.json`, scale `experiments/factory-scale-funnel/*-summary.json`, multi-rule `experiments/multi-rule/summary.json`.
The columns count verifier repeats, not independent tasks. See the inventory above for lineage and version counts.
The multi-rule quality card also records 63 behavior rules, each decisive on its template's ten tasks, and 12/12 byte-identical independent implementations with gpt-6.2-sol. Edge cases not triggered by fixtures remain untested.
Source: multi-rule `rules.json`, `summary.json`, `reimpl.json` and [results](../experiments/multi-rule/RESULTS.md).

### Fresh full audits

| Target | Checked | Generation failed | Errors | must-reject | unknown | Unlabeled static | Wall seconds | Exit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| tasks/version-compare | 13 | 0 | 0 | 6 | 4 | 3 | 8.835 | 0 |
| packs/vertical_sql_pilot | 66 | 4 | 0 | 32 | 19 | 15 | 44.703 | 0 |

Source: `/tmp/wd-vc.json` and `/tmp/wd-pilot.json`, generated with the full-tier commands below. The sanitized counts are retained in [audit-summary.json](../experiments/technical-report/audit-summary.json).
The pilot also has four generation-failed labels. Neither run recorded must-accept, judgment changes or runtime anomalies.
All checked must-reject cases met their expected reward. Unknown cases are not counted as passing or rejected by label.
The runner assigns 2 and 12 mutation cases must-reject respectively, based on declared artifacts and instructions. These are automatic labels, not independently confirmed semantic judgments.
No mutation in these runs has an independently confirmed must-reject label; a semantic mutation kill rate is therefore not reported.

## Observed failure modes

The finish counts above include successful trials that did not stop. In the multi-rule archive all 33 turn-limit records still received reward 1.
The study reports document repeated file inspections, malformed command responses and truncated replies. At 512 tokens the specification study had 537 truncated replies in 540 turns and no source-writing command; its failure is not evidence that all solutions were implemented incorrectly.
Source: [specification study](../experiments/difficulty-ladder/spec/RESULTS.md), [interacting rules study](../experiments/difficulty-ladder/rules/RESULTS.md), [multi-rule results](../experiments/multi-rule/RESULTS.md) and the calibration reports.

In the fresh audits, nop, tests-precreate and early exit each received reward 0 on all six tasks. These negative cases passed their expected judgments.
A process error or missing reward is not a rejected submission. The separate behavior acceptance and verifier comparison guides describe labeled checks for this distinction.

## Limitations

- One local model, one prompt, temperature 0 and small repeated trial counts; deterministic trajectories and related templates are not independent samples.
- Docker is the only implemented runtime backend. Podman compatibility is unknown.
- Many mutation labels are unknown; automatic must-reject labels require semantic review before use in a kill-rate estimate.
- Static rules fail open on unsupported forms and can produce false positives. Direct Docker audit does not reproduce all Harbor enforcement.
- Network-dependent verifiers and mutable dependencies can affect results. Wall times depend on service and host load.
- OpenEnv integration is a preview; its CLI does not load third-party grader entry points in the documented version.
- Fixed and derived fixtures do not establish unseen-input coverage; family splits do not establish generalization or absence of exposure.

Designed but not built: model-driven exploration of review leads, automated post-freeze regression, a cloud backend, and multi-model confirmation.

## Reproduction

Run from the measured checkout with honestenv installed and Harbor 0.27.0 on PATH. Select the intended daemon by setting `DOCKER_HOST` to its address; the measured runs used a dedicated local Docker daemon.

```sh
for d in tasks packs/*/; do
    printf '%s ' "$d"; find "$d" -mindepth 2 -maxdepth 2 -name task.toml | wc -l
done
find experiments -name 'trial-*.json' | cut -d/ -f2 | sort | uniq -c
for e in calibration-baseline difficulty-ladder multi-rule pilot-model-trials; do
    honestenv calibrate $(find "experiments/$e" -name 'trial-*.json' -exec dirname {} \; | sort -u) --out "/tmp/cal-$e.json" --ks 1,5
done
export DOCKER_HOST="<docker-daemon>"
honestenv audit tasks/version-compare --out /tmp/wd-vc.json --tier full --timeout-sec 300
honestenv audit packs/vertical_sql_pilot --out /tmp/wd-pilot.json --tier full --timeout-sec 300
```

For family counts, group `lineage.json` tasks by `family_id` and `split`; count `excluded` and `exposure_log` entries and read `FREEZE.json` versions, revisions and retractions.
For factory results, count passing stages and aggregate the SQL checkpoint's `items[].stages.docker.data` reward lists; the other summary JSON files provide `stages` and `rewards`.
For upstream and pilot records, count the outcome rows in the linked reports and distinguish missing reward from zero. See the [experiment index](../experiments/README.md) for provenance.
