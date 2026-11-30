# Multi-rule factory quality card

The `multi-rule-v1` source produces 40 tasks across four data-processing templates, with 32 train and 8 eval tasks. Each template contributes 8 train and 2 eval tasks.

| Template | Rules exercised | Deliberate trap |
| --- | --- | --- |
| ranked-window | Global maximum-date exclusion, department minimum, decimal half-up rounding and tie order | A department falls below the minimum after the window exclusion; a top-k boundary value differs under float and SQLite rounding. |
| dedup-reversal | Numeric version selection, void handling and zero-valued dates | Version strings `9` and `10` compare differently as strings and numbers. |
| nearest-rank-p95 | Client-error exclusion, minimum sample size and nearest-rank percentile | A service lies below the threshold; an excluded client error changes another service's percentile. |
| normalized-join-orphans | Strip, casefold, orphan count, orphan keys and sorting | Whitespace and case variants match existing customers. |

For every task, a local variant changes one listed rule at a time, and its output must differ from the reference output. All listed rules were decisive in all ten tasks per template. The verifier checks fixture SHA-256 before checking the output; tampering must print `FIXTURE_MISMATCH <path>` and be rejected in both repeats. The naive baseline must run successfully and be rejected.

Independent implementations from the instruction text and the fixture files alone matched the reference output byte-for-byte for each template at seeds 3, 17 and 31. Details appear in the [results](../experiments/multi-rule/RESULTS.md).

Model difficulty has not yet been measured. The four synthetic templates and deterministic fixtures do not establish performance on other distributions; fixed expected outputs check the concrete fixtures rather than generalization.

The funnel excluded no candidates. Each Docker gate ran twice per task: oracle 80/80 reward 1, nop 80/80 reward 0, tamper-fixture 80/80 reward 0 with both mismatch markers, and naive-baseline 80/80 reward 0 with successful solve execution.
