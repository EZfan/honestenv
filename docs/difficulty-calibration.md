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
Thinking is disabled. The single model uses the `react-v1` prompt and a
separate verifier container. Each built-in task is assigned three trials;
each factory sample is assigned two. The 15 pilot trials recorded in
`experiments/w16/` are reused with the same settings.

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
| packs/vertical_sql_factory/17-0 | 2/2 | 3 | 6.1 | None observed |
| packs/vertical_sql_factory/17-2 | 2/2 | 2 | 7.0 | None observed |
| packs/text_log_factory/23-0 | 0/2 | 2 | 10.0 | non-passing reward |
| packs/text_log_factory/23-3 | 0/2 | 30 | 322.1 | non-passing reward, turn limit, nonzero command exit |
| packs/csv_transform_factory/29-0 | 2/2 | 5 | 42.3 | None observed |
| packs/csv_transform_factory/29-1 | 2/2 | 5 | 27.5 | None observed |
| packs/vertical_sql_pilot/bounded-topk | 3/3 | 5 | 38.1 | None observed |
| packs/vertical_sql_pilot/dirty-recovery | 3/3 | 30 | 670.4 | turn limit, nonzero command exit |
| packs/vertical_sql_pilot/joined-ledger | 3/3 | 3 | 51.4 | None observed |
| packs/vertical_sql_pilot/precision-window | 3/3 | 30 | 456.3 | turn limit, nonzero command exit |
| packs/vertical_sql_pilot/schema-drift | 3/3 | 4 | 94.9 | None observed |

42/42 new trials were completed; `experiments/w16/` contributes 15 existing trials. The operator reported approximately 3.44 hours of wall-clock time, including one interruption. The recorded durations of the 42 new trials sum to 1.09 hours, excluding the pilot records. Among 21 task groups, 17 have identical command sequences across trials; among the 15 groups of three trials, 12 have identical sequences.

The pilot configurations omit `task_digest` and `pack_version`, which are present in the new records. In the second precision-window trial, a `DONE` command returned exit code 127.

Reliable built-in tasks: bind-config, cut-field, date-shift, invoice-cents, job-order, record-sort, reservation-window, text-normalize, version-compare (9/10). A 3/3 result is conditional on this protocol.

For `quoted-csv`, the recorded model smoke test returns `[['']]` for a single empty line, whereas the task requires `[[]]`; all three verifier rewards are 0. The verifier process exit code is 0 because it writes the reward separately. Reaching the turn limit can coexist with a passing reward, as the table shows.

In the first `text_log_factory/23-3` trial, the model repeatedly issued the same log-inspection command through the final turns, reached the turn limit, and received reward 0.

Both `text_log_factory/23-0` trials used the seventh whitespace-separated field
as the host and the ninth as the status. The generated log places the host in
the first field and the status in the eighth; both trials received reward 0.

## Suggested labels

These are suggestions for this protocol; no task or pack metadata was changed. Two trials do not establish the 3/3 reliability criterion.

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
| packs/vertical_sql_factory/17-0 | not set | 2/2 | undetermined; add a third trial |
| packs/vertical_sql_factory/17-2 | not set | 2/2 | undetermined; add a third trial |
| packs/text_log_factory/23-0 | not set | 0/2 | hard candidate |
| packs/text_log_factory/23-3 | not set | 0/2 | hard candidate |
| packs/csv_transform_factory/29-0 | not set | 2/2 | undetermined; add a third trial |
| packs/csv_transform_factory/29-1 | not set | 2/2 | undetermined; add a third trial |
| packs/vertical_sql_pilot/bounded-topk | hard | 3/3 | easy (protocol-specific) |
| packs/vertical_sql_pilot/dirty-recovery | hard | 3/3 | easy (protocol-specific) |
| packs/vertical_sql_pilot/joined-ledger | hard | 3/3 | easy (protocol-specific) |
| packs/vertical_sql_pilot/precision-window | hard | 3/3 | easy (protocol-specific) |
| packs/vertical_sql_pilot/schema-drift | hard | 3/3 | easy (protocol-specific) |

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
