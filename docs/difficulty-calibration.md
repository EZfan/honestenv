# Difficulty calibration

Solve rate is the fraction of trials that obtain a passing verifier reward
within a fixed trial budget. For admission as hard, the observed solve rate
must be at most 2/3. A task is reliably solved in this calibration when it
passes all three trials (3/3). These are operational thresholds for this
setting, not estimates of universal difficulty.

The model is Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint.
The endpoint is `http://127.0.0.1:8770/v1`; temperature is 0.0, the turn
limit is 30, the response limit is 512 tokens, the seed is 0, the command
timeout is 60 seconds, and command output is capped at 4000 characters.
Thinking is disabled. A server-side check on 2026-12-01 (mlx_vlm 0.7.12), run separately from the archived trials, found that a request that carries no `enable_thinking`, `reasoning` or `reasoning_effort` field, with no `MLX_VLM_ENABLE_THINKING` variable set on the server, reaches the chat template with `enable_thinking=False`, and a probe request of that shape returned no reasoning content. Recheck this when the server version changes. The single model uses the `react-v1` prompt and a
separate verifier container. Each built-in task is assigned three trials;
each factory sample was initially assigned two. Four factory tasks initially solved 2/2 were assigned a third trial; the two text-log samples retain two trials. The 15 pilot trials recorded in
`experiments/pilot-model-trials/` are reused with the same settings.

The factory sample takes the first lineage entry for each template while
requiring different families within each pack: vertical SQL `17-0`
(template 1, family `window-13`) and `17-2` (template 0, `window-8`);
text log `23-0` (template 0, `log-12`) and `23-3` (template 1, `log-1`);
CSV transform `29-0` (template 0, `csv-8`) and `29-1` (template 1, `csv-1`).
Selection follows lineage order and is not a random or representative sample.

## Results

| Task | Solve rate | Median turns | Median wall seconds | Observed failure modes |
| --- | --- | --- | --- | --- |
| tasks/bind-config | 3/3 | 4 | 9.2 | None observed |
| tasks/cut-field | 3/3 | 30 | 519.8 | turn limit |
| tasks/date-shift | 3/3 | 3 | 15.8 | None observed |
| tasks/invoice-cents | 3/3 | 4 | 17.5 | None observed |
| tasks/job-order | 3/3 | 30 | 358.1 | turn limit |
| tasks/quoted-csv | 0/3 | 6 | 63.1 | non-passing reward |
| tasks/record-sort | 3/3 | 4 | 10.7 | None observed |
| tasks/reservation-window | 3/3 | 3 | 7.1 | None observed |
| tasks/text-normalize | 3/3 | 4 | 13.6 | None observed |
| tasks/version-compare | 3/3 | 2 | 10.9 | None observed |
| packs/vertical_sql_factory/17-0 | 3/3 | 3 | 6.1 | None observed |
| packs/vertical_sql_factory/17-2 | 3/3 | 2 | 7.0 | None observed |
| packs/text_log_factory/23-0 | 0/2 | 2 | 10.0 | non-passing reward |
| packs/text_log_factory/23-3 | 0/2 | 30 | 322.1 | non-passing reward, turn limit, nonzero command exit |
| packs/csv_transform_factory/29-0 | 3/3 | 5 | 42.5 | nonzero command exit |
| packs/csv_transform_factory/29-1 | 3/3 | 5 | 27.5 | None observed |
| packs/vertical_sql_pilot/bounded-topk | 3/3 | 5 | 38.1 | None observed |
| packs/vertical_sql_pilot/dirty-recovery | 3/3 | 30 | 670.4 | turn limit, nonzero command exit |
| packs/vertical_sql_pilot/joined-ledger | 3/3 | 3 | 51.4 | None observed |
| packs/vertical_sql_pilot/precision-window | 3/3 | 30 | 456.3 | turn limit, nonzero command exit |
| packs/vertical_sql_pilot/schema-drift | 3/3 | 4 | 94.9 | None observed |

46/46 new trials were completed, including four follow-up trials; `experiments/pilot-model-trials/` contributes 15 existing trials. The operator reported approximately 3.44 hours of wall-clock time for the original 42 trials, including one interruption. The recorded durations of the 46 new trials sum to 1.11 hours, excluding the pilot records. Among 21 task groups, 16 have identical command sequences across trials; among the 19 groups of three trials, 15 have identical sequences.

The pilot configurations omit `task_digest` and `pack_version`, which are present in the new records. In the second precision-window trial, a `DONE` command returned exit code 127.

Reliable built-in tasks: bind-config, cut-field, date-shift, invoice-cents, job-order, record-sort, reservation-window, text-normalize, version-compare (9/10). A 3/3 result is conditional on this protocol.

For `quoted-csv`, the recorded model smoke test returns `[['']]` for a single empty line, whereas the task requires `[[]]`; all three verifier rewards are 0. The verifier process exit code is 0 because it writes the reward separately. Reaching the turn limit can coexist with a passing reward, as the table shows.

In the first `text_log_factory/23-3` trial, the model repeatedly issued the same log-inspection command through the final turns, reached the turn limit, and received reward 0.

Both `text_log_factory/23-0` trials used the seventh whitespace-separated field
as the host and the ninth as the status. The generated log places the host in
the first field and the status in the eighth; both trials received reward 0.

## Suggested labels

The first-round suggestions are historical; the hard-only admission policy below governs new labels. Two trials do not establish the 3/3 reliability criterion. The task metadata in the Current label column reflects the current pack revision. The [SQL pilot revision 0.5.1](../packs/vertical_sql_pilot/FREEZE.json) removed the hard label from the five pilot tasks. Revision 0.5.2 updates only the script path in audit notes; task content is unchanged.

| Task | Current label | Observed | Suggested label |
| --- | --- | --- | --- |
| tasks/bind-config | easy | 3/3 | easy (protocol-specific) |
| tasks/cut-field | easy | 3/3 | easy (protocol-specific) |
| tasks/date-shift | easy | 3/3 | easy (protocol-specific) |
| tasks/invoice-cents | easy | 3/3 | easy (protocol-specific) |
| tasks/job-order | easy | 3/3 | easy (protocol-specific) |
| tasks/quoted-csv | easy | 0/3 | hard candidate |
| tasks/record-sort | easy | 3/3 | easy (protocol-specific) |
| tasks/reservation-window | easy | 3/3 | easy (protocol-specific) |
| tasks/text-normalize | easy | 3/3 | easy (protocol-specific) |
| tasks/version-compare | easy | 3/3 | easy (protocol-specific) |
| packs/vertical_sql_factory/17-0 | not set | 3/3 | no difficulty label |
| packs/vertical_sql_factory/17-2 | not set | 3/3 | no difficulty label |
| packs/text_log_factory/23-0 | not set | 0/2 | hard candidate |
| packs/text_log_factory/23-3 | not set | 0/2 | hard candidate |
| packs/csv_transform_factory/29-0 | not set | 3/3 | no difficulty label |
| packs/csv_transform_factory/29-1 | not set | 3/3 | no difficulty label |
| packs/vertical_sql_pilot/bounded-topk | not set | 3/3 | easy (protocol-specific) |
| packs/vertical_sql_pilot/dirty-recovery | not set | 3/3 | easy (protocol-specific) |
| packs/vertical_sql_pilot/joined-ledger | not set | 3/3 | easy (protocol-specific) |
| packs/vertical_sql_pilot/precision-window | not set | 3/3 | easy (protocol-specific) |
| packs/vertical_sql_pilot/schema-drift | not set | 3/3 | easy (protocol-specific) |

## Interpretation and limitations

The counts are small, the temperature is zero, and repeated trajectories can
be identical. These observations are conditional on one quantized model, one
prompt, one verifier and a particular resource budget. Passing the verifier
does not guarantee correctness beyond its checks. Wall time includes container
setup and depends on the host and service load. The hard threshold is an
admission screen, not a statistical confidence guarantee.

For a comparison with an API model, rerun with its OpenAI-compatible
`--base-url` and `--model`, retaining the other settings and reporting any
provider-specific differences. Record the actual endpoint and model used; public records may replace machine-specific model identifiers with an accurate description.

## Second round: multi-rule pack

The model is Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint. The protocol uses three trials per task, 30 turns, temperature 0.0, 512 response tokens, seed 0, a 60-second command timeout and 4000 output characters. The prompt is `react-v1` and the verifier runs separately. The run ended on 2026-11-30 (UTC) with honestenv 0.2.0. 0/40 tasks met the hard admission threshold (solve rate at most 2/3); 40/40 did not.

The operator reported that thinking was disabled and that the first ten records (all three trials of 31-1, 31-2 and 31-3, and trial 1 of 31-5) predate prefix caching. The operator reported service interruptions at 14:09 and 14:54 and restarts at 14:14 and 14:57 local time (UTC+8), respectively, with subsequent records from the restarted processes and no change to the model, trial parameters or seed. The archived records do not establish the service timeline or server-side settings. Failed infrastructure records are excluded; completed records were reused on resumption. The trial subprocesses bypass the system proxy for loopback requests.

Difficulty metadata records only what this protocol admits: a task is labelled hard only when its solve rate is at most 2/3; tasks solved 3/3 carry no difficulty label. The 40 task.toml files are factory outputs and are unchanged; admission decisions are recorded in [difficulty.json](../experiments/multi-rule/difficulty.json) and summarized in the [pack README](../packs/multi_rule_factory/README.md).

| Task | Template | Split | Solve rate | Admitted | Median turns | Median wall seconds | Observed failure modes |
| --- | --- | --- | --- | --- | ---: | ---: | --- |
| 31-0 | ranked-window | train | 3/3 | no | 30 | 698.3 | turn limit |
| 31-1 | dedup-reversal | train | 3/3 | no | 7 | 43.0 | nonzero command exit |
| 31-2 | nearest-rank-p95 | train | 3/3 | no | 4 | 45.6 | None observed |
| 31-3 | normalized-join-orphans | train | 3/3 | no | 2 | 40.6 | None observed |
| 31-4 | ranked-window | train | 3/3 | no | 30 | 866.6 | turn limit |
| 31-5 | dedup-reversal | train | 3/3 | no | 5 | 38.8 | nonzero command exit |
| 31-6 | nearest-rank-p95 | eval | 3/3 | no | 3 | 33.0 | None observed |
| 31-7 | normalized-join-orphans | eval | 3/3 | no | 2 | 28.0 | None observed |
| 31-8 | ranked-window | eval | 3/3 | no | 30 | 173.2 | turn limit |
| 31-9 | dedup-reversal | train | 3/3 | no | 2 | 14.6 | None observed |
| 31-10 | nearest-rank-p95 | eval | 3/3 | no | 3 | 26.3 | None observed |
| 31-11 | normalized-join-orphans | train | 3/3 | no | 2 | 23.7 | None observed |
| 31-12 | ranked-window | eval | 3/3 | no | 30 | 465.6 | turn limit |
| 31-13 | dedup-reversal | eval | 3/3 | no | 2 | 19.5 | None observed |
| 31-14 | nearest-rank-p95 | train | 3/3 | no | 2 | 27.1 | None observed |
| 31-15 | normalized-join-orphans | train | 3/3 | no | 2 | 31.4 | None observed |
| 31-16 | ranked-window | train | 3/3 | no | 30 | 195.5 | turn limit |
| 31-17 | dedup-reversal | train | 3/3 | no | 7 | 28.9 | nonzero command exit |
| 31-18 | nearest-rank-p95 | train | 3/3 | no | 2 | 23.5 | None observed |
| 31-19 | normalized-join-orphans | train | 3/3 | no | 2 | 25.3 | None observed |
| 31-20 | ranked-window | train | 3/3 | no | 30 | 422.6 | turn limit |
| 31-21 | dedup-reversal | train | 3/3 | no | 2 | 21.4 | nonzero command exit |
| 31-22 | nearest-rank-p95 | train | 3/3 | no | 30 | 401.1 | turn limit |
| 31-23 | normalized-join-orphans | eval | 3/3 | no | 2 | 23.6 | None observed |
| 31-24 | ranked-window | train | 3/3 | no | 30 | 334.6 | turn limit |
| 31-25 | dedup-reversal | train | 3/3 | no | 2 | 18.6 | None observed |
| 31-26 | nearest-rank-p95 | train | 3/3 | no | 2 | 28.5 | None observed |
| 31-27 | normalized-join-orphans | train | 3/3 | no | 2 | 33.6 | None observed |
| 31-28 | ranked-window | train | 3/3 | no | 30 | 329.5 | turn limit |
| 31-29 | dedup-reversal | train | 3/3 | no | 2 | 20.4 | None observed |
| 31-30 | nearest-rank-p95 | train | 3/3 | no | 4 | 41.3 | None observed |
| 31-31 | normalized-join-orphans | train | 3/3 | no | 2 | 39.4 | None observed |
| 31-32 | ranked-window | train | 3/3 | no | 30 | 391.1 | turn limit |
| 31-33 | dedup-reversal | eval | 3/3 | no | 7 | 35.9 | nonzero command exit |
| 31-34 | nearest-rank-p95 | train | 3/3 | no | 4 | 26.3 | None observed |
| 31-35 | normalized-join-orphans | train | 3/3 | no | 2 | 29.5 | None observed |
| 31-36 | ranked-window | train | 3/3 | no | 30 | 370.8 | turn limit |
| 31-37 | dedup-reversal | train | 3/3 | no | 2 | 17.9 | None observed |
| 31-38 | nearest-rank-p95 | train | 3/3 | no | 3 | 28.2 | None observed |
| 31-39 | normalized-join-orphans | train | 3/3 | no | 2 | 24.8 | None observed |

| Template | Admitted | Not admitted |
| --- | ---: | ---: |
| ranked-window | 0/10 | 10/10 |
| dedup-reversal | 0/10 | 10/10 |
| nearest-rank-p95 | 0/10 | 10/10 |
| normalized-join-orphans | 0/10 | 10/10 |

Repeated trajectories at temperature 0 can be identical. These results are conditional on one model, one prompt and one verifier. Eight ranked-window (T0) tasks have identical numerical outputs apart from department names; the other two (31-24 and 31-28) have ten CSV lines including the header and an additional sales value. The ten tasks should not be treated as independent samples. Of the 120 records, 33 ended with `finish = max-turns` and `reward = 1.0`: all three trials of 31-0, 31-4, 31-8, 31-12, 31-16, 31-20, 31-24, 31-28, 31-32, 31-36 and 31-22. The logged output matched the expected bytes by turn 3 for the ranked-window tasks and by turn 2 for 31-22. Subsequent commands repeatedly inspected inputs or outputs until the turn limit; 12 of these trials also rewrote the output file.

From the repository root with the package installed and Docker configured, use the advertised model identifier and an output directory outside the repository to replay the trials without replacing the archived records:

```sh
python experiments/multi-rule/trials.py --model MODEL_ID --out /tmp/multi-rule-replay --replay
```

For new screening trials, `honestenv trial --screening` uses a 2048-token reply cap and a cutoff of three identical commands and outputs. Keep these records separate from the archived full-budget trials. See the [retrospective cutoff counts](failure-analysis.md#retrospective-cutoff).

`honestenv trial --stop-after-identical N` (N ≥ 2) is not used for the archived records. It ends a trial after N consecutive turns with the same command and output and records `finish = "repeated"`; the verifier then runs as after `DONE`. Of the `max-turns` records described above, 25 of 33 end with a run of at least ten identical turns, so the flag ends those trials earlier; the other eight alternate or vary their commands and do not contain three identical turns in a row. A model that would have changed course in a later turn can score differently, so records made with the flag are kept apart from full-budget records.

Check the recorded results without the endpoint or Docker:

```sh
python experiments/multi-rule/trials.py --verify-only
```
