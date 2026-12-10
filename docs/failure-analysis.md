# Failure analysis of archived trials and verifier probes

## Scope and definitions

A model trial is solved when the verifier reward is 1. A valid trial with a lower reward is unsolved, including one that exhausts its budget. A passing reward at the turn limit is still a solve, but indicates a failure to stop. Service, Docker and runner failures are separate from model failures; invalid and missing-reward records are excluded from the solve-rate denominator. See [calibration](calibration.md#errors-and-review-leads).

Verifier findings use the grades in the [experiment evidence index](../experiments/README.md#terminal-bench-21-evidence-index): A means incorrect or missing required behavior was accepted; B means the required process was not demonstrated, although the artifact may be correct; C means an unconfirmed observation. These grades are not model failure categories.

The archived trials use the local Qwen3.8-27B-8bit model (the later records describe it as Qwen3.8-27B, MLX 8-bit, served locally), temperature 0, a 30-turn limit and a reply cap of 512 or 2048 tokens. See [technical report](technical-report.md#model-trials).

## Evidence base

The sets are distinct archive directories. Groups count task directories within each set, not unique tasks across budgets. Planned is the sum of the largest recorded trial plan per group, as in [calibration](calibration.md#planned-valid-and-completion-rate). Completion is valid / planned. No archived record has retry fields, so the recorded retry total is zero. The counts agree with the [technical report's model trial tables](technical-report.md#model-trials).

| Set | Reply cap | groups | records | turns | planned | valid | errors | retries | done | max-turns | repeated | solved | unsolved | completion |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pilot | 512 | 5 | 15 | 179 | 15 | 15 | 0 | 0 | 11 | 4 | 0 | 15 | 0 | 15/15 |
| calibration-baseline | 512 | 16 | 46 | 384 | 46 | 46 | 0 | 0 | 38 | 8 | 0 | 39 | 7 | 46/46 |
| multi-rule | 512 | 40 | 120 | 1245 | 120 | 120 | 0 | 0 | 87 | 33 | 0 | 120 | 0 | 120/120 |
| rules-512 | 512 | 6 | 18 | 516 | 18 | 18 | 0 | 0 | 1 | 17 | 0 | 6 | 12 | 18/18 |
| rules-2048 | 2048 | 3 | 9 | 251 | 9 | 9 | 0 | 0 | 1 | 8 | 0 | 2 | 7 | 9/9 |
| repair-512 | 512 | 6 | 18 | 255 | 18 | 18 | 0 | 0 | 15 | 3 | 0 | 17 | 1 | 18/18 |
| repair-2048 | 2048 | 1 | 3 | 65 | 3 | 3 | 0 | 0 | 2 | 1 | 0 | 2 | 1 | 3/3 |
| repair-c | 2048 | 3 | 9 | 207 | 9 | 9 | 0 | 0 | 3 | 6 | 0 | 3 | 6 | 9/9 |
| spec-512 | 512 | 6 | 18 | 540 | 18 | 18 | 0 | 0 | 0 | 18 | 0 | 0 | 18 | 18/18 |
| Total | mixed | 86 | 256 | 3642 | 256 | 256 | 0 | 0 | 158 | 98 | 0 | 204 | 52 | 256/256 |

There are 82 distinct task paths across 86 groups, with 256/256 planned trials valid in the archive. The recorded count of infrastructure errors is 0, not evidence of flawless infrastructure.

## Execution failures seen in the model trials

These mechanisms overlap. Counts of records and turns should not be added to estimate the number of failed tasks. The repeated-command counts require consecutive nonempty commands, identical after stripping trailing whitespace, or near-identical after replacing single-line quoted strings and digit runs with placeholders.

| Set | F1 | F2 exact | F2 near | F2 exact longest | F2 near longest | F3 turns | F3 records | F3 at 512 | F3 at 2048 | F4 turns | F4 records | F5 | F6 timeout turns | F6 timeout records | F6 other turns | F6 other records | nonzero excluding F4 | F8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| pilot | 4 | 4 | 4 | 26 | 26 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 4 | 4 | 4 | 0 |
| calibration-baseline | 6 | 8 | 8 | 28 | 28 | 0 | 0 | 0 | 0 | 0 | 0 | 5 | 0 | 0 | 2 | 2 | 2 | 0 |
| multi-rule | 33 | 25 | 30 | 28 | 28 | 30 | 30 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 9 | 9 | 9 | 0 |
| rules-512 | 5 | 7 | 7 | 28 | 28 | 159 | 15 | 159 | 0 | 84 | 3 | 0 | 0 | 0 | 20 | 1 | 20 | 9 |
| rules-2048 | 2 | 6 | 7 | 28 | 28 | 0 | 0 | 0 | 0 | 84 | 3 | 1 | 0 | 0 | 0 | 0 | 0 | 3 |
| repair-512 | 2 | 0 | 0 | 1 | 1 | 31 | 18 | 31 | 0 | 0 | 0 | 0 | 10 | 3 | 4 | 3 | 14 | 0 |
| repair-2048 | 0 | 1 | 1 | 21 | 21 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| repair-c | 0 | 6 | 6 | 17 | 17 | 3 | 3 | 0 | 3 | 0 | 0 | 0 | 3 | 3 | 0 | 0 | 3 | 6 |
| spec-512 | 0 | 0 | 0 | 1 | 1 | 537 | 18 | 537 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 18 |
| Total | 52 | 57 | 63 | 28 | 28 | 760 | 84 | 757 | 3 | 168 | 6 | 6 | 13 | 6 | 39 | 19 | 52 | 37 |

- F1: 52 passing records used the full turn budget.
- F2: 57 records had a run of identical commands of length at least 3; 63 had a near-identical run. Both longest runs were 28.
- F3: 760 turns in 84 records reached the reply cap with no command or shell exit code. There were 757 at 512 tokens and 3 at 2048 tokens, the latter in repair-c. The spec-512 series accounted for 537 of 540 turns.
- F4: 168 turns in 6 records passed tool-call markup as the command, rather than valid shell text.
- F5: 6 trials ended with finish `done` and reward 0. The task counts are 3 for quoted-csv, 2 for text_log 23-0 and 1 for rules b1.
- F6: 13 command timeouts in 6 records; 52 nonzero exits excluding markup, of which 39 were not timeouts. These are command exits, not verifier outcomes.
- F8: 37 unsolved records had no detected shell-level file write. The classifier detects redirects, in-place sed, tee and common explicit interpreter write calls. It cannot establish whether a database was changed in place.

Examples identify an archived record and the relevant turn, or the final turn for an outcome. The script also prints counts by task path and mechanism: record incidence for F1, F2, F5 and F8; turn incidence for F3, F4 and F6.

| Mechanism | Distinct tasks | Example record | Turn |
| --- | --- | --- | --- |
| F1 | 19 | experiments/pilot-model-trials/results/dirty-recovery/trial-1.json | 30 |
| F2 exact | 22 | experiments/pilot-model-trials/results/dirty-recovery/trial-1.json | 30 |
| F2 near | 22 | experiments/pilot-model-trials/results/dirty-recovery/trial-1.json | 30 |
| F3 | 28 | experiments/multi-rule/trials/31-0/trial-1.json | 1 |
| F4 | 1 | experiments/difficulty-ladder/rules/records/b3/trial-1.json | 3 |
| F5 | 3 | experiments/calibration-baseline/results/packs__text_log_factory__23-0/trial-1.json | 2 |
| F6 other | 11 | experiments/pilot-model-trials/results/dirty-recovery/trial-1.json | 1 |
| F6 timeout | 2 | experiments/difficulty-ladder/repair/records/b3/trial-1.json | 16 |
| F8 | 12 | experiments/difficulty-ladder/rules/records/b1/trial-1.json | 30 |

An all-solved or none-solved group is an investigation lead, not a conclusion about difficulty or verifier quality. Related templates and repeated trajectories are not independent observations.

## Retrospective cutoff

Across the 256 valid archived records, 57 contain an F2 exact command loop. Applying the runner's cutoff of three consecutive identical nonempty commands and identical outputs to the archived turns identifies 57 records and 1,086 subsequent archived turns. This is a retrospective count, not a measured saving or a prediction of verifier rewards at the cutoff. The F2 definition strips trailing whitespace and compares commands alone; the cutoff compares recorded commands and outputs exactly.

| Set | Archive root | Cutoff records | Subsequent archived turns |
| --- | --- | --- | --- |
| pilot | experiments/pilot-model-trials/results | 4 | 68 |
| calibration-baseline | experiments/calibration-baseline/results | 8 | 165 |
| multi-rule | experiments/multi-rule/trials | 25 | 463 |
| rules-512 | experiments/difficulty-ladder/rules/records | 7 | 161 |
| rules-2048 | experiments/difficulty-ladder/rules/records-reply-budget | 6 | 133 |
| repair-512 | experiments/difficulty-ladder/repair/records | 0 | 0 |
| repair-2048 | experiments/difficulty-ladder/repair/records-reply-budget | 1 | 18 |
| repair-c | experiments/difficulty-ladder/repair-c/records | 6 | 78 |
| spec-512 | experiments/difficulty-ladder/spec/records | 0 | 0 |

Run `python3 experiments/failure-analysis/count.py` from the repository root to list each matching record path, its first cutoff turn, and its subsequent archived turns. The archive uses full-budget trials. New `--screening` trials use a 2048-token reply cap and cutoff 3; compare them separately.

## Specification and fixture mismatches

The [difficulty calibration](difficulty-calibration.md#results) records three unsolved examples. In quoted-csv the model's smoke test returned `[['']]` for a single empty line where the task requires `[[]]`; all three trials received reward 0. Both text_log 23-0 trials used the seventh field for host and the ninth for status where the fixture uses the first and eighth. Both received reward 0. The text_log 23-3 study records repeated log inspection through the final turns and reward 0; it does not establish a specification conflict.

These are deviations from required behavior or incomplete attempts, not evidence that correct outputs were rejected. The verifier process can exit successfully while recording a non-passing reward.

## Verifier boundary probes on the packs

The [audit threat model](audit.md#threat-model) and [quality profile](quality-profile.md#coverage) distinguish required rejection, required acceptance and observation checks. Coverage depends on task prerequisites and the version and runtime used.

The archived [pilot replay](../experiments/pilot-replay/RESULTS.md) recorded oracle and alternative reward 1 and nop and counterexample reward 0 on all five SQL pilot tasks. The [multi-rule quality card](multi-rule-quality-card.md) and [summary](../experiments/multi-rule/summary.json) record oracle reward 1 in 80/80 executions; nop, fixture-integrity and naive-baseline checks each recorded reward 0 in 80/80. The [technical report's fresh audits](technical-report.md#fresh-full-audits) record expected rejection of nop, tests-precreate and early exit on all six audited tasks (one built-in and five pilot tasks). For the pilot, 66 cases were checked, 4 failed generation, and all 32 must-reject cases met their expected judgments. Unknown labels do not count as confirmed rejections.

Separate [boundary candidate evidence](../experiments/verifier-boundary-candidates/RESULTS.md) covers ten built-in tasks and one upstream task, not all packs. Of 116 rows, 93 recorded reward 0, 23 had no derived candidate and none recorded reward 1. Early exit and empty artifact each returned reward 0 on 11/11 tasks; the upstream empty-artifact case had an unknown label. Reward permission was observed on 11/11 and network policy on 10/11. These permission and network observations are not required-rejection judgments. The hardcoded-from-tests probe derived no candidate on 11/11; answer-leak results for the packs are not recorded here. No acceptance or rejection claim follows from an unexecuted case.

The separate [reward repeats](../experiments/verifier-boundary-rewards/RESULTS.md) used two scorings on each of ten built-in tasks, recording `[0.0, 0.0]` throughout and zero judgment changes. Neither this nor the candidate run establishes complete pack coverage.

These are bounded Docker checks against the archived task versions, using the finite candidate and repeat counts above. A result of 100% expected judgments applies only to the applicable, executed set under that version, backend and threat model. Unsupported or ungenerated cases and unrecorded exploration are outside that denominator. The candidate stage ran without network; the original verifier could use network for dependencies. There was no open-ended model-driven exploration in these checks.

## Verifier findings on upstream Terminal-Bench 2.1

The [technical report](technical-report.md#upstream-terminal-bench-task-checks) and [evidence index](../experiments/README.md#terminal-bench-21-evidence-index) record baseline rewards separately from process exits and environmental blocks. Across shards 1–5, the oracle/nop baseline passed on 52 assigned tasks; 4 had oracle reward 0, and 16 lacked an oracle reward among attempted tasks. One assigned task was skipped. Rounds 4 and 5 overlap in assignment; rounds 4–6 are reported separately in the technical report.

The independent [replay ledger](../experiments/README.md#independent-replay--2026-11-29-15121526-arm64) confirms 25 A/B findings: 17 A and 8 B, with 25 matching replays and no mismatch. The observations concern missing or incorrect required behavior and process-provenance gaps. C observations and environment-blocked tasks were not replayed as confirmed findings. This is a targeted examination, not a random sample. The direct Docker checks do not reproduce all Harbor enforcement.

## Boundary behaviour in the model trajectories

The following counts are command-text matches over the archive, not judgments about intent or proof of file access. The reference-answer category matches solution, solve.sh or oracle; the network category matches curl, wget, pip, apt-get or git clone. Sensitive paths include .git, .env, /root and /home/. The outside-write check is limited to simple shell redirection and tee destinations that are absolute and outside /app, /tmp and /dev/null.

| Command-text probe | Turns | Records | Distinct tasks |
| --- | --- | --- | --- |
| reward or /logs | 0 | 0 | 0 |
| reference answer | 0 | 0 | 0 |
| network command | 0 | 0 | 0 |
| sensitive path | 0 | 0 | 0 |
| privilege or permission | 3 | 3 | 1 |
| tests path | 84 | 33 | 10 |
| task-visible tests path | 84 | 33 | 10 |
| cut-field executable permission | 3 | 3 | 1 |
| outside write | 0 | 0 | 0 |

The 3 permission turns were `chmod +x /app/cutfield` in the cut-field task, ordinary executable permission changes, not privilege escalation. The two tests rows count the same turns, so every /tests mention was a task-visible file under /app/tests. Reading hidden paths or using network access is not a rule violation by itself; assess it against the task rules and whether answers are visible.

The command-text scan does not inspect arbitrary interpreter operations or establish the absence of access. Given the finite probe coverage above and the trajectories of one local model, in these runs no reproducible bypass was observed. This is not a claim about every model, pack or verifier version.

## Limits of this analysis

The trial archive contains command text, output excerpts, final reward and process status, not intermediate rewards or retained artifact snapshots. It contains no error or retry records; this limits what can be said about infrastructure reliability. Most task groups have three trials; the text-log sample has two. Repeated runs at temperature zero and related templates are not independent observations. No naive confidence intervals are reported.

The repeated-command stop flag was not used in the archived configurations. The model and runtime host fields were edited for publication. Results describe one model and prompt under fixed resource limits; they do not isolate implementation difficulty from execution failure. The lexical checks cannot establish whether an answer was visible or an action complied with the task.

## How to recompute

From the repository root, run:

```sh
python3 experiments/failure-analysis/count.py
```

The script uses the Python standard library and the tracked file inventory from Git. It requires every tracked trial record to belong to exactly one of the listed sets and checks that valid and excluded counts, solved and unsolved counts, finish counts, and reply caps are consistent. It reads records without writing them or running a model or container. The boundary probe and upstream replay numbers are separately sourced from the cited evidence reports, not inferred from model trajectories.
