# W23 funnel results

Each candidate uses two oracle and two nop verifier repeats. Docker uses the dedicated colima socket and task images are removed after each gate.

## text-log-v1 (seed 23, count 40)

| Stage | Input | Passed | Exclusions by reason | Seconds |
| --- | ---: | ---: | --- | ---: |
| generate | 40 | 40 | `{}` | 0.000 |
| deduplicate | 40 | 40 | `{}` | 0.003 |
| materialize | 40 | 40 | `{}` | 0.022 |
| static | 40 | 40 | `{}` | 22.228 |
| docker | 40 | 40 | `{}` | 90.482 |
| stability | 40 | 40 | `{}` | 0.000 |
| split | 40 | 40 | `{}` | 0.000 |

Reward distributions across all repeats: oracle `{'1.0': 80}`, nop `{'0.0': 80}`; exclusions: `{}`.

## csv-transform-v1 (seed 29, count 40)

| Stage | Input | Passed | Exclusions by reason | Seconds |
| --- | ---: | ---: | --- | ---: |
| generate | 40 | 40 | `{}` | 0.000 |
| deduplicate | 40 | 40 | `{}` | 0.003 |
| materialize | 40 | 40 | `{}` | 0.021 |
| static | 40 | 40 | `{}` | 22.585 |
| docker | 40 | 40 | `{}` | 87.463 |
| stability | 40 | 40 | `{}` | 0.000 |
| split | 40 | 40 | `{}` | 0.000 |

Reward distributions across all repeats: oracle `{'1.0': 80}`, nop `{'0.0': 80}`; exclusions: `{}`.
