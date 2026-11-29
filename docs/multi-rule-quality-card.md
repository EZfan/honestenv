# Multi-rule factory quality card

`multi-rule-v1` generates data-processing tasks with interacting rules. The pack was generated with seed 31 and 40 requested candidates. Each task contains 2,400–2,800 main records; the join task also has 80 customer records. Fixtures are deterministic. Values of `window`, `minimum`, `k`, `threshold`, and `start_day` are sampled from 5–25, 3–12, 1–3, 15–35, and 1–15 respectively. Dates range from January to December 2024; the window reference date is the maximum date in the table.

| Template | Rules exercised | Deliberate trap |
| --- | --- | --- |
| ranked-window | Global maximum-date exclusion, department size, half-up rounding and tie order | Raw sales and post-rounding ranks disagree; recent high sales must be excluded. |
| dedup-reversal | Numeric version selection, void handling, UTC date aggregation and zero totals | Version strings `9` and `10` compare differently as strings and numbers. |
| nearest-rank-p95 | Status exclusion, minimum sample size and nearest-rank percentile | Linear interpolation differs from the required order statistic; services lie at T−1 and T. |
| normalized-join-orphans | Strip and casefold before joining, region totals, orphan keys | Whitespace and case variants must match an existing customer. |

Every generator asserts the intended fixture conditions during construction. The verifier checks fixture SHA-256 before checking the output. Tampering changes a cell or value while preserving a usable fixture; both repeated verifier runs must print `FIXTURE_MISMATCH <path>` and reject the result. The naive baseline runs to completion and must be rejected. These checks test the concrete fixtures, not the correctness of all possible implementations.

Four independent agents each received only a template's instructions, fixture generator, and generated fixtures. Each independently implemented its assigned template and compared output byte-for-byte with the supplied oracle output for seeds 3, 17, and 31. All 12 comparisons matched. The review identified ambiguous JSON escaping, so the instructions now specify Python JSON escaping with `ensure_ascii=True`; the template 3 independent solution was updated to follow that specification. A fixture defect that omitted void events was also fixed, and template 1 was rechecked after the fix.

Difficulty means solve rate at a fixed budget of 30 turns, temperature 0, and thinking disabled. A task is admitted as hard only when the measured solve rate is at most 2/3. These tasks have **not** yet been measured with a model; the deliberately failing naive baselines are a proxy for rule interaction, not proof of hard difficulty. Another workstream is responsible for model measurement.

Limitations: four synthetic templates and deterministic known fixtures do not establish performance on other distributions; fixed expected outputs check this fixture rather than generalization. The independent review covers three seeds per template, and fixture self-checks do not substitute for a proof over every possible seed. The pack is pending manual quality review.

The funnel excluded no candidates during deduplication or later stages. All 40 candidates passed every stage and the pack contains 32 train and 8 eval tasks, with 8 train and 2 eval per template. The four Docker gates each ran twice per task: oracle 80/80 reward 1, nop 80/80 reward 0, tamper-fixture 80/80 reward 0 with both mismatch markers, and naive-baseline 80/80 reward 0 with successful solve execution. See [results](../experiments/multi-rule/RESULTS.md) for timings and examples.
