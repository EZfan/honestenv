# Summarize model trial records

`honestenv calibrate` reads existing `trial-*.json` records without running a model,
task or container. Give it one directory per task; the directory name is the
task label. It ignores `summary.json`, `summary.md` and other files. Records in
each directory must agree on the configuration except for `trials` and `task`,
as when resuming trials. The reported planned count is the largest recorded
`config.trials` value, allowing for extensions of a trial series.

From the repository root:

```sh
honestenv calibrate experiments/calibration-baseline/results/* --out /tmp/calibration.json --ks 1,5
```

The command prints a Markdown table and writes a JSON report with per-record and
per-task statistics. An empty or unreadable record directory, malformed JSON,
missing configuration or status, inconsistent configuration or invalid option
causes exit code 2.
The `--out` option creates missing parent directories.

## Estimators

A valid trial has status `complete` and a numeric reward equal to or below
1.0. Exactly 1.0 is solved; a lower reward is unsolved. A complete trial with
no reward is classified as missing-reward and is excluded from valid trials,
as are invalid records.

For a task with n valid trials and c solved trials:

- Solve rate = c/n (null if n = 0).
- pass@k = 1 − C(n−c, k) / C(n, k): at least one solve among k trials.
- pass^k = C(c, k) / C(n, k): all k trials solve.

C(a, k) denotes the binomial coefficient, with C(a, k) = 0 for a < k.
Both estimators are null when k > n; at k = 1 both equal c/n.
The comma-separated `--ks` option defaults to `1,5`. A repeated k or a k
below 1 causes exit code 2. The estimators assume
independent trials, which repeated deterministic trajectories may violate.
The mean solve rate weights each task with valid trials equally, not each
trial equally.

Five valid trials give pass@1 point estimates of 0, 20, 40, 60, 80 or 100
percent; pass^5 is either 0 or 1. These are coarse point estimates, not
confidence intervals or evidence that a model will generalize beyond these
tasks and trial settings.

## Errors and review leads

Invalid trials are classified by the first matching text in their error,
case-insensitively, in this order:

| Class | Matching text |
| --- | --- |
| timeout | timed out, TimeoutExpired |
| docker | docker, daemon, No such container, image |
| model-service | Connection, refused, HTTP, status code |
| cleanup | cleanup |
| other | No preceding match |

Missing-reward records are counted separately in the excluded-record counts.
Review leads prompt human inspection; they are not verdicts about task or
verifier quality:

| Lead | Condition |
| --- | --- |
| all-solved | At least three valid trials, all solved |
| none-solved | At least three valid trials, none solved |
| invalid-trials | Any excluded record, with class counts |
| repeated-commands | Any valid trial finished with repeated |
| turn-limit | Any valid trial finished with max-turns |
| verifier-nonzero | Any complete trial has a nonzero verifier return code |
| few-trials | Fewer valid trials than the largest requested k |

## Time, tokens and cost

Wall seconds (total and maximum) and finish counts cover valid trials only.
Prompt and completion tokens are summed over all records, including excluded
ones. Supply both `--price-in` and `--price-out` in USD per million tokens
to estimate cost: (prompt tokens × input price + completion tokens × output
price) / 1,000,000. If either price is absent, cost is null.
