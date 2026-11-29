# W23 scale quality card

| Source | Tasks | Template 0 / 1 | Train / eval | Deduplication exclusions | Docker gate |
| --- | ---: | --- | --- | ---: | --- |
| `parameterized-sql-v1` | 50 | 26 / 24 | 40 / 10 | 0 | 50/50 passed (W17 checkpoint) |
| `text-log-v1` | 40 | 24 / 16 | 33 / 7 | 0 | 40/40 passed |
| `csv-transform-v1` | 40 | 24 / 16 | 38 / 2 | 0 | 40/40 passed |

The SQL parameters recorded for W17 are window 10–362, threshold 85–9830, and k 1–4. The new sources use parameter-derived fixture seeds and record counts. The log source also uses k, time-window bounds and thresholds; the CSV source does not use those log-specific parameters. Observed ranges below cover all generated candidates.

- `text-log-v1`: size 5014–5998, k 2–15, start 0–28, duration 1–30, threshold 246–4949.
- `csv-transform-v1`: record count 5008–5975; daily fixture date count is derived from that count.

Each new Docker gate ran two verifier repeats for both the oracle and nop. The observed reward distributions and stage timings are in [RESULTS](../experiments/w23/RESULTS.md). The SQL Docker evidence is in [W17](../experiments/w17/RESULTS.md).

Limitations: each source has only two templates; difficulty is uncalibrated; eval splits have not been manually reviewed. The new verifiers calculate expected output from fixture files inside the task environment, so they do not protect against an agent modifying those inputs. These synthetic tasks and baseline checks do not measure model performance. See [W16](../experiments/w16/) for the earlier exploratory survey.
