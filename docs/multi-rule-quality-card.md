# Multi-rule factory quality card

The `multi-rule-v1` source produces 40 tasks across four data-processing templates, with 32 train and 8 eval tasks. Each expected output is distinct across the entire pack.

| Template | Train | Eval | Distinct expected outputs (train / eval) |
| --- | ---: | ---: | --- |
| ranked-window | 8 | 2 | 8 / 2 |
| dedup-reversal | 8 | 2 | 8 / 2 |
| nearest-rank-p95 | 8 | 2 | 8 / 2 |
| normalized-join-orphans | 8 | 2 | 8 / 2 |

The 63 behavior rules are bound to the instruction text by [rules.json](../experiments/multi-rule/rules.json) and a unit test. For every task each deviation is run independently; a failed process or missing output is not decisive.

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

## Edge cases not exercised

| Template | Edge-case clause | Fixture coverage |
| --- | --- | --- |
| ranked-window | If no department qualifies, write only the header. | Not triggered by any fixture |
| dedup-reversal | write {} when no dates contribute. | Not triggered by any fixture |
| nearest-rank-p95 | write {} if none qualify. | Not triggered by any fixture |
| normalized-join-orphans | Use empty arrays and zero when appropriate. | Not triggered by any fixture |

## Independent implementation comparisons

Each of the 12 comparisons was implemented by a fresh-context gpt-6.2-sol agent. Each received only the instruction and the listed fixture files, treating that directory as the task's working directory. The archived prompts, source and outputs are in [reimpl/](../experiments/multi-rule/reimpl/); [reimpl.json](../experiments/multi-rule/reimpl.json) records the instruction and fixture digests, output byte counts and digests, reference digests, model and timestamp. 12/12 outputs matched byte-for-byte. Replay with `python experiments/multi-rule/reimpl_verify.py` from the repository root.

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

## Docker gate results

The funnel excluded 0 candidates. Each Docker gate ran twice per task: oracle reward 1 in 80/80; nop, tamper-fixture and naive-baseline reward 0 in 80/80, 80/80 and 80/80 respectively. Both tamper repeats emitted the fixture mismatch marker. Tampered reference and naive solve executions succeeded. Each built image was checked for absence of generate.py and output files.

To replay the Docker gates for a packaged task from a clone, the naive baseline script is regenerated from the generator when its untracked workdir copy is absent. The regenerated script is used only if the regenerated task is byte-identical to the packaged task and its parameter hash matches lineage.json when that file exists.

The verifier checks fixture SHA-256 before output equality. The four synthetic templates and deterministic fixtures do not establish performance on other distributions; fixed expected outputs check the concrete fixtures rather than generalization.

## Model trial difficulty admission

The model is Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint. The protocol uses three trials per task, 30 turns, temperature 0.0, 512 response tokens, seed 0, a 60-second command timeout and 4000 output characters. The operator reported that thinking was disabled. The prompt is `react-v1` and the verifier runs separately. The run ended on 2026-11-30 (UTC) with honestenv 0.2.0. 0/40 tasks met the hard admission threshold (solve rate at most 2/3); 40/40 did not.

Admission by template: ranked-window: 0/10; dedup-reversal: 0/10; nearest-rank-p95: 0/10; normalized-join-orphans: 0/10. See the [calibration report](difficulty-calibration.md) and [task-level decisions](../experiments/multi-rule/difficulty.json).

The generated task metadata is unchanged. The model trial results are protocol-specific, not estimates of general difficulty.
