# Multi-rule funnel results

Seed 31, 40 requested candidates. Each Docker gate ran two verifier repeats.

| Stage | Input | Passed | Excluded | Seconds |
| --- | ---: | ---: | --- | ---: |
| generate | 40 | 40 | `{}` | 0.000 |
| deduplicate | 40 | 40 | `{}` | 0.003 |
| materialize | 40 | 40 | `{}` | 2.368 |
| static | 40 | 40 | `{}` | 23.660 |
| docker | 40 | 40 | `{}` | 121.826 |
| stability | 40 | 40 | `{}` | 0.000 |
| split | 40 | 40 | `{}` | 0.001 |

Reward distributions across 80 repeats per gate: oracle `1.0: 80`, nop `0.0: 80`, tamper-fixture `0.0: 80`, naive-baseline `0.0: 80`. All 40 tamper cases emitted the expected fixture mismatch marker in both repeats; all 40 naive solutions and all 40 tampered reference solutions exited with solve rc=0.

Two concrete differences on seed 31:

- Template 0, `31-0`, department `dept0`: the reference outputs employee 5 with sales `99.99`; the naive solution includes recent employee 9 with sales `9999.00`.
- Template 1, `31-1`: the reference includes `"2024-02-01":0` for a zero-valued contributing event; the string-version baseline omits the date.

Independent instruction-only reimplementations matched oracle bytes for seeds 3, 17, and 31 for each template; details and limitations are in the [quality card](../../docs/multi-rule-quality-card.md).
