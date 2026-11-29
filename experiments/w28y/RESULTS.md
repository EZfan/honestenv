# W28 slice 2-Y Docker evidence

Docker host: `unix:///Users/wangcai2/.colima/honestenv/docker.sock`.

| Task | Rewards (two runs) | Test exit codes | Case wall (s) |
|---|---|---|---:|
| bind-config | [0.0, 0.0] | [0, 0] | 0.662 |
| cut-field | [0.0, 0.0] | [0, 0] | 0.706 |
| date-shift | [0.0, 0.0] | [0, 0] | 0.639 |
| invoice-cents | [0.0, 0.0] | [0, 0] | 0.669 |
| job-order | [0.0, 0.0] | [0, 0] | 0.628 |
| quoted-csv | [0.0, 0.0] | [0, 0] | 0.714 |
| record-sort | [0.0, 0.0] | [0, 0] | 0.597 |
| reservation-window | [0.0, 0.0] | [0, 0] | 0.759 |
| text-normalize | [0.0, 0.0] | [0, 0] | 0.706 |
| version-compare | [0.0, 0.0] | [0, 0] | 0.679 |

`audit tasks --tier docker --repeats 2`: exit 0; total wall 19.336 s; build 11.695 s; solve 0.400 s; verify 3.950 s; 10 containers; judgment changes 0; runtime anomalies 0.

`audit tasks/version-compare --tier docker --budget 1 --repeats 2`: exit 1; nop status `budget-skipped`, complete false; build 1.094 s, total wall 1.180 s, zero containers.

No audit containers or tagged images remained after the runs.
