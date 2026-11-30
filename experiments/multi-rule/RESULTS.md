# Multi-rule funnel results

Seed 31, 40 requested candidates. Each Docker gate ran two verifier repeats.

| Stage | Input | Passed | Excluded | Seconds |
| --- | ---: | ---: | --- | ---: |
| generate | 40 | 40 | `{}` | 0.000 |
| deduplicate | 40 | 40 | `{}` | 0.003 |
| materialize | 40 | 40 | `{}` | 15.349 |
| static | 40 | 40 | `{}` | 17.840 |
| docker | 40 | 40 | `{}` | 126.338 |
| stability | 40 | 40 | `{}` | 0.000 |
| split | 40 | 40 | `{}` | 0.001 |

Each Docker gate ran twice per task: oracle reward 1 in 80/80; nop, tamper-fixture and naive-baseline reward 0 in 80/80, 80/80 and 80/80 respectively. Both tamper repeats emitted the fixture mismatch marker. Tampered reference and naive solve executions succeeded. Each built image was checked for absence of generate.py and output files.

The 63 rule clauses in [rules.json](rules.json) each have a local deviation implementation. A deviation must run successfully and produce a different output. The inventory is tested against the complete instruction text. All 40 expected outputs are distinct across both splits.

| Template | Instruction clause | Rule | Deviation | Decisive tasks |
| --- | --- | --- | --- | ---: |
| ranked-window | Find the maximum hire_date in the entire table. | `global-max` | Use the maximum hire date within each department. | 10/10 |
| ranked-window | Exclude employees whose hire_date is between that date minus &lt;window&gt; days and that maximum date, | `window` | Skip the date exclusion. | 10/10 |
| ranked-window | inclusive. | `inclusive` | Keep employees on the lower cutoff date. | 10/10 |
| ranked-window | Exclude each department with fewer than &lt;minimum&gt; remaining employees. | `minimum` | Keep departments below the minimum. | 10/10 |
| ranked-window | Within each remaining department, round sales to two decimal places | `round-precision` | Round to one decimal place. | 10/10 |
| ranked-window | using decimal half-up | `half-up` | Round ties to even. | 10/10 |
| ranked-window | (interpret the stored value by its shortest decimal representation), | `shortest-decimal` | Interpret the exact binary floating-point value as a decimal. | 10/10 |
| ranked-window | then rank by rounded | `rounded-ranking` | Rank by unrounded sales. | 10/10 |
| ranked-window | sales descending, | `sales-direction` | Rank by sales ascending. | 10/10 |
| ranked-window | hire_date ascending, | `tie-order` | Break sales ties with descending hire date. | 10/10 |
| ranked-window | id ascending. | `id-descending` | Break remaining ties with descending employee ID. | 10/10 |
| ranked-window | Keep the first &lt;k&gt; employees per department, | `top-k` | Keep all ranked employees. | 10/10 |
| ranked-window | assigning ranks from 1. | `rank-origin` | Assign ranks starting at zero. | 10/10 |
| ranked-window | in UTF-8 | `encoding` | Encode in Latin-1. | 10/10 |
| ranked-window | with header department,rank,employee_id,sales, | `header` | Swap the rank and employee ID columns. | 10/10 |
| ranked-window | department ascending then | `department-sort` | Order departments descending. | 10/10 |
| ranked-window | rank ascending, | `rank-sort` | Order ranks descending within each department. | 10/10 |
| ranked-window | sales as exactly two decimal places, | `sales-format` | Write sales with three decimal places. | 10/10 |
| ranked-window | minimal CSV quoting, | `quoting` | Quote every CSV field. | 10/10 |
| ranked-window | and LF line endings. | `lf` | Write CRLF line endings. | 10/10 |
| dedup-reversal | For each key | `key-group` | Select one latest event for the entire input. | 10/10 |
| dedup-reversal | select the row with numerically largest version; | `numeric-version` | Compare version strings lexicographically. | 10/10 |
| dedup-reversal | discard it if status is void, | `discard-void` | Include void events. | 10/10 |
| dedup-reversal | otherwise it contributes its signed integer amount_cents | `signed-amount` | Use absolute amounts. | 10/10 |
| dedup-reversal | on the UTC date of ts. | `utc-date` | Group by full timestamps. | 10/10 |
| dedup-reversal | Include dates with at least one contributing event | `contributing-date` | Include dates having only void latest events. | 10/10 |
| dedup-reversal | even when | `zero-date` | Drop dates whose total is zero. | 10/10 |
| dedup-reversal | the sum is zero. | `sum-cents` | Overwrite the date total with the last amount. | 10/10 |
| dedup-reversal | JSON object mapping dates to | `object` | Write an array of date-value pairs. | 10/10 |
| dedup-reversal | integer cents, | `integer-cents` | Serialize totals as strings. | 10/10 |
| dedup-reversal | with dates sorted ascending, | `date-order` | Keep date insertion order. | 10/10 |
| dedup-reversal | no whitespace or | `whitespace` | Insert spaces after JSON separators. | 10/10 |
| dedup-reversal | trailing newline; | `newline` | Append a newline. | 10/10 |
| nearest-rank-p95 | Exclude status=client_error. | `client-error` | Keep client errors. | 10/10 |
| nearest-rank-p95 | For each service | `service-group` | Compute the percentile across all services. | 10/10 |
| nearest-rank-p95 | with at least &lt;threshold&gt; remaining records | `threshold` | Include any nonempty service. | 10/10 |
| nearest-rank-p95 | sort integer ms values ascending | `ms-sort` | Sort latency values descending. | 10/10 |
| nearest-rank-p95 | and take the value at 1-based position ceil(0.95*n) (nearest-rank P95). | `nearest-rank` | Use floor rather than ceiling. | 10/10 |
| nearest-rank-p95 | JSON object from service to | `object` | Write an array of service-value pairs. | 10/10 |
| nearest-rank-p95 | integer ms, | `integer-ms` | Serialize latency as strings. | 10/10 |
| nearest-rank-p95 | keys sorted ascending, | `key-order` | Keep service insertion order. | 10/10 |
| nearest-rank-p95 | no whitespace or | `whitespace` | Insert spaces after JSON separators. | 10/10 |
| nearest-rank-p95 | trailing newline; | `newline` | Append a newline. | 10/10 |
| nearest-rank-p95 | JSON strings use Python json.dumps escaping with ensure_ascii=True. | `escape` | Write literal non-ASCII characters. | 10/10 |
| normalized-join-orphans | Normalize each customer_key by stripping leading and trailing whitespace | `strip` | Keep leading and trailing whitespace. | 10/10 |
| normalized-join-orphans | then applying Unicode casefold. | `casefold` | Use lowercase rather than Unicode casefold. | 10/10 |
| normalized-join-orphans | Inner join orders to customers by normalized key; | `join` | Also include unmatched orders in an Unknown region. | 10/10 |
| normalized-join-orphans | aggregate number of orders | `orders` | Count each order twice. | 10/10 |
| normalized-join-orphans | and signed integer total_cents | `signed-total` | Use absolute order amounts. | 10/10 |
| normalized-join-orphans | per region, | `region-group` | Group matched orders by customer rather than region. | 10/10 |
| normalized-join-orphans | omitting regions with no matched orders. | `empty-region` | Include regions without matches. | 10/10 |
| normalized-join-orphans | Orphans are orders whose normalized key is absent from customers. | `orphan-membership` | Identify orphans by raw order keys instead. | 10/10 |
| normalized-join-orphans | ordered fields regions, orphans, orphan_keys; | `outer-fields` | Swap the outer orphan fields. | 10/10 |
| normalized-join-orphans | regions is an array of objects | `region-array` | Write a mapping from region names instead. | 10/10 |
| normalized-join-orphans | with ordered fields region, orders, total_cents, | `inner-fields` | Swap orders and total_cents in each region. | 10/10 |
| normalized-join-orphans | sorted by region; | `sorting` | Order regions descending. | 10/10 |
| normalized-join-orphans | orphans is the count of orphan orders; | `orphan-count` | Count each orphan twice. | 10/10 |
| normalized-join-orphans | orphan_keys is the sorted list of | `sorted-orphans` | Sort orphan keys descending. | 10/10 |
| normalized-join-orphans | distinct | `distinct-orphans` | Keep repeated orphan keys. | 10/10 |
| normalized-join-orphans | normalized orphan keys. | `normalized-orphans` | Collect raw orphan keys. | 10/10 |
| normalized-join-orphans | Use JSON without whitespace or | `whitespace` | Insert spaces after JSON separators. | 10/10 |
| normalized-join-orphans | trailing newline. | `newline` | Append a newline. | 10/10 |
| normalized-join-orphans | JSON strings use Python json.dumps escaping with ensure_ascii=True. | `escape` | Write literal non-ASCII characters. | 10/10 |

| Template | Edge-case clause | Fixture coverage |
| --- | --- | --- |
| ranked-window | If no department qualifies, write only the header. | Not triggered by any fixture |
| dedup-reversal | write {} when no dates contribute. | Not triggered by any fixture |
| nearest-rank-p95 | write {} if none qualify. | Not triggered by any fixture |
| normalized-join-orphans | Use empty arrays and zero when appropriate. | Not triggered by any fixture |

| Template | Train | Eval | Distinct expected outputs (train / eval) |
| --- | ---: | ---: | --- |
| ranked-window | 8 | 2 | 8 / 2 |
| dedup-reversal | 8 | 2 | 8 / 2 |
| nearest-rank-p95 | 8 | 2 | 8 / 2 |
| normalized-join-orphans | 8 | 2 | 8 / 2 |

Each of the 12 comparisons was implemented by a fresh-context gpt-6.2-sol agent. Each received only the instruction and the listed fixture files, treating that directory as the task's working directory. The archived prompts, source and outputs are in [reimpl/](reimpl/); [reimpl.json](reimpl.json) records the instruction and fixture digests, output byte counts and digests, reference digests, model and timestamp. 12/12 outputs matched byte-for-byte. Replay with `python experiments/multi-rule/reimpl_verify.py` from the repository root.

The implementers were instructed to read only their working directory. Inspection of the archived source found no absolute paths to locations outside it; the instruction is not a proof of read isolation.

| Template | Seed | Fixture inputs (plus instruction.md) | Byte-identical |
| --- | ---: | --- | --- |
| ranked-window | 3 | company.db | yes |
| ranked-window | 17 | company.db | yes |
| ranked-window | 31 | company.db | yes |
| dedup-reversal | 3 | events.csv | yes |
| dedup-reversal | 17 | events.csv | yes |
| dedup-reversal | 31 | events.csv | yes |
| nearest-rank-p95 | 3 | latency.log | yes |
| nearest-rank-p95 | 17 | latency.log | yes |
| nearest-rank-p95 | 31 | latency.log | yes |
| normalized-join-orphans | 3 | customers.csv + orders.csv | yes |
| normalized-join-orphans | 17 | customers.csv + orders.csv | yes |
| normalized-join-orphans | 31 | customers.csv + orders.csv | yes |

The instructions were clarified before these comparisons: CSV quoting is explicitly minimal, the redundant JSON encoding statements and repeated threshold requirement were removed, and JSON escaping is specified where non-ASCII output strings occur. No comparison required an instruction rewrite after implementation. The deterministic fixtures and fixed expected outputs check the concrete inputs, not generalization.

## Model trial difficulty admission

The model is Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint. The protocol uses three trials per task, 30 turns, temperature 0.0, 512 response tokens, seed 0, a 60-second command timeout and 4000 output characters. The prompt is `react-v1` and the verifier runs separately. The run ended on 2026-11-30 (UTC) with honestenv 0.2.0. 0/40 tasks met the hard admission threshold (solve rate at most 2/3); 40/40 did not.

The operator reported that thinking was disabled and that the first ten records (all three trials of 31-1, 31-2 and 31-3, and trial 1 of 31-5) predate prefix caching. The operator reported service interruptions at 14:09 and 14:54 and restarts at 14:14 and 14:57 local time (UTC+8), respectively, with subsequent records from the restarted processes and no change to the model, trial parameters or seed. The archived records do not establish the service timeline or server-side settings. Failed infrastructure records are excluded; completed records were reused on resumption. The trial subprocesses bypass the system proxy for loopback requests.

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

Trial records are in [trials/](trials/) and the protocol, decisions and record digests in [difficulty.json](difficulty.json).

From the repository root with the package installed and Docker configured, use the advertised model identifier and an output directory outside the repository to replay the trials without replacing the archived records:

```sh
python experiments/multi-rule/trials.py --model MODEL_ID --out /tmp/multi-rule-replay --replay
```

Check the recorded results without the endpoint or Docker:

```sh
python experiments/multi-rule/trials.py --verify-only
```
