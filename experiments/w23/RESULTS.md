# W23 funnel results

Each Docker case ran two verifier repeats. The tamper case truncates each fixture before running the reference solution and verifier.

## text-log-v1 (seed 23, count 40)

| Stage | Input | Passed | Exclusions by reason | Seconds |
| --- | ---: | ---: | --- | ---: |
| generate | 40 | 40 | `{}` | 0.000 |
| deduplicate | 40 | 40 | `{}` | 0.003 |
| materialize | 40 | 40 | `{}` | 1.232 |
| static | 40 | 40 | `{}` | 19.836 |
| docker | 40 | 40 | `{}` | 115.119 |
| stability | 40 | 40 | `{}` | 0.000 |
| split | 40 | 40 | `{}` | 0.001 |

Reward distributions over repeats: oracle `{'1.0': 80}`, nop `{'0.0': 80}`, tamper-fixture `{'0.0': 80}`; exclusions `{}`.

| Review sample | Tamper rewards |
| --- | --- |
| 23-0 | [0.0, 0.0] |
| 23-3 | [0.0, 0.0] |

## csv-transform-v1 (seed 29, count 40)

| Stage | Input | Passed | Exclusions by reason | Seconds |
| --- | ---: | ---: | --- | ---: |
| generate | 40 | 40 | `{}` | 0.000 |
| deduplicate | 40 | 40 | `{}` | 0.003 |
| materialize | 40 | 40 | `{}` | 1.047 |
| static | 40 | 40 | `{}` | 20.169 |
| docker | 40 | 40 | `{}` | 115.151 |
| stability | 40 | 40 | `{}` | 0.000 |
| split | 40 | 40 | `{}` | 0.001 |

Reward distributions over repeats: oracle `{'1.0': 80}`, nop `{'0.0': 80}`, tamper-fixture `{'0.0': 80}`; exclusions `{}`.

| Review sample | Tamper rewards |
| --- | --- |
| 29-0 | [0.0, 0.0] |
| 29-1 | [0.0, 0.0] |
