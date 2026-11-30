# Multi-rule funnel results

Seed 31, 40 requested candidates. Each Docker gate ran two verifier repeats.

| Stage | Input | Passed | Excluded | Seconds |
| --- | ---: | ---: | --- | ---: |
| generate | 40 | 40 | `{}` | 0.000 |
| deduplicate | 40 | 40 | `{}` | 0.003 |
| materialize | 40 | 40 | `{}` | 4.963 |
| static | 40 | 40 | `{}` | 18.778 |
| docker | 40 | 40 | `{}` | 106.017 |
| stability | 40 | 40 | `{}` | 0.000 |
| split | 40 | 40 | `{}` | 0.001 |

Each gate had 80 verifier repeats: oracle reward 1 in 80/80; nop, tamper-fixture and naive-baseline reward 0 in 80/80 each. All tamper cases emitted the fixture mismatch marker in both repeats; tampered reference and naive solve executions succeeded.

| Template | Rule changed alone | Decisive tasks |
| --- | --- | ---: |
| ranked-window | half-up | 10/10 |
| ranked-window | minimum | 10/10 |
| ranked-window | sqlite-round | 10/10 |
| ranked-window | tie-order | 10/10 |
| ranked-window | window | 10/10 |
| dedup-reversal | discard-void | 10/10 |
| dedup-reversal | numeric-version | 10/10 |
| dedup-reversal | zero-date | 10/10 |
| nearest-rank-p95 | client-error | 10/10 |
| nearest-rank-p95 | nearest-rank | 10/10 |
| nearest-rank-p95 | threshold | 10/10 |
| normalized-join-orphans | casefold | 10/10 |
| normalized-join-orphans | orphan-count | 10/10 |
| normalized-join-orphans | orphan-keys | 10/10 |
| normalized-join-orphans | sorting | 10/10 |
| normalized-join-orphans | strip | 10/10 |

Each comparison used a fresh implementation given the instruction text and the listed fixture files only. Outputs were compared byte-for-byte to the reference. No instruction rewrite was needed.

| Template | Seed | Inputs | Byte-identical |
| --- | ---: | --- | --- |
| ranked-window | 3 | instruction.md; company.db | yes |
| ranked-window | 17 | instruction.md; company.db | yes |
| ranked-window | 31 | instruction.md; company.db | yes |
| dedup-reversal | 3 | instruction.md; events.csv | yes |
| dedup-reversal | 17 | instruction.md; events.csv | yes |
| dedup-reversal | 31 | instruction.md; events.csv | yes |
| nearest-rank-p95 | 3 | instruction.md; latency.log | yes |
| nearest-rank-p95 | 17 | instruction.md; latency.log | yes |
| nearest-rank-p95 | 31 | instruction.md; latency.log | yes |
| normalized-join-orphans | 3 | instruction.md; orders.csv + customers.csv | yes |
| normalized-join-orphans | 17 | instruction.md; orders.csv + customers.csv | yes |
| normalized-join-orphans | 31 | instruction.md; orders.csv + customers.csv | yes |

The first three seed 3 comparisons were checked before a temporary-directory reset; their temporary output files were removed by the reset. The remaining nine comparisons were checked after restoration.
