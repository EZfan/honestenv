# W28 slice 2-Y Docker evidence

Docker host: `unix:///Users/wangcai2/.colima/honestenv/docker.sock`.

| Task | Rewards (two runs) | Test exit codes | Case wall (s) |
|---|---|---|---:|
| bind-config | [0.0, 0.0] | [0, 0] | 0.628 |
| cut-field | [0.0, 0.0] | [0, 0] | 0.713 |
| date-shift | [0.0, 0.0] | [0, 0] | 0.618 |
| invoice-cents | [0.0, 0.0] | [0, 0] | 0.802 |
| job-order | [0.0, 0.0] | [0, 0] | 0.705 |
| quoted-csv | [0.0, 0.0] | [0, 0] | 0.760 |
| record-sort | [0.0, 0.0] | [0, 0] | 0.769 |
| reservation-window | [0.0, 0.0] | [0, 0] | 0.810 |
| text-normalize | [0.0, 0.0] | [0, 0] | 0.608 |
| version-compare | [0.0, 0.0] | [0, 0] | 0.589 |

`audit tasks --tier docker --repeats 2`: exit 0; total wall 15.113 s; build 7.743 s; solve 0.430 s; verify 4.089 s; 10 containers; judgment changes 0; runtime anomalies 0.

Repeating the same command with `--resume`: exit 0; build 0.000 s; wall 0.165 s. All checked cases were skipped, so this demonstrates state reuse rather than image reuse; case cost totals in the state remain historical.

Separate image reuse check: `audit tasks/version-compare --tier docker --repeats 2 --budget 0.1` returned exit 1 and `budget-skipped` after build 1.096 s; `docker image inspect honestenv-audit-93c298586a1a` confirmed the image remained. Running the same audit with `--resume` returned exit 0, with image lookup/build phase 0.022 s and wall 0.726 s; the runner reused the inspected image and removed it on completion.
