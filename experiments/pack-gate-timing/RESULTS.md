# Full-tier gate timing

Can the 50-task frozen SQL pack complete the full quality gate within 15 minutes? All three recorded runs did, including static checks and all generated executable Docker cases: the single-scoring cold and hot runs and the five-scoring run. The measurements do not establish a cache speedup.

## Fixed configuration

The following configuration describes the cold and hot single-scoring runs.

- Date: 2026-12-03; repository revision: `68cbe60f9f00b4a90357d7c857c41732c76efe61`; task pack: `packs/vertical_sql_factory`, version 1.0.0. The audit content hashes of all tasks are in [summary.json](summary.json).
- Tier: full; concurrency: 2; operation timeout: 60 s; repeats: 1; seed: 0; network: `none`. No wall budget, resume, network override or case-limit override; the default case limit is 1000.
- Profile: `honestenv-core`, version 2, digest `65e610b291913aeb35c82ea670866a20808d06a5e4a5a378fc62f493ea404336`; plan: `4-fresh-verifier-each-case`. Each Docker case uses a fresh separate verifier container.
- Host: Mac17,14, macOS 27.0.1; Python 3.14.8, honestenv 0.3.0, Harbor 0.27.0. Docker daemon: 14 CPUs, 41973669888 bytes of memory, Docker 29.5.2, Ubuntu 24.04.4 LTS. The CLI ran under the host Python 3.14.8; the task images run Python 3.12.
- All task environments build from `python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b`. The complete output of `docker images --format '{{.Repository}}:{{.Tag}} {{.ID}}'` before the cold run is recorded in `configuration.base_images_before_cold` in the JSON.

The cold run started without any audit images or containers. Existing base images and the daemon's build cache were left intact. The hot run followed immediately after completion; audit images were removed by the runner, so it rebuilt them with the warm build cache. Before and after each invocation, the audit and funnel container filters and the `honestenv-*` image filter returned nothing. The pre-existing container inventory checksum was unchanged.

## Measurements

| Metric | Cold | Hot |
| --- | ---: | ---: |
| Exit code | 0 | 0 |
| Complete | true | true |
| Command wall (s) | 212.506 | 211.145 |
| Results | 724 | 724 |
| Audit wall (s) | 212.394 | 211.049 |
| Containers | 1048 | 1048 |
| Build (s) | 14.472 | 12.083 |
| Solve (s) | 18.109 | 18.148 |
| Verify (s) | 76.164 | 76.045 |
| Judgment changes | 0 | 0 |
| Runtime anomalies | 0 | 0 |
| Checked | 674 | 674 |
| Generation failed | 50 | 50 |
| Errors | 0 | 0 |
| Timeouts | 0 | 0 |
| Budget skipped | 0 | 0 |
| Kill rate | 1.000 | 1.000 |
| False rejection rate | null | null |

Command wall time is measured around the entire CLI subprocess using the monotonic clock. Audit wall time is the runner's `summary.totals.wall_s`. Build, solve and verify values sum phase durations across the run; they are not additive wall-time components with concurrent execution. The local elapsed time and total container count represent the measured cost; no model calls or monetary cost are included.

Both runs produced 724 results, including 150 static checks and 524 executed and judged Docker cases. Generation failures are recorded as planned cases without execution; neither run had an error or timeout. The 50 generation failures are one `mutation:restore-artifact:/app/query.sql` case per task: the operator restores a pre-existing copy of the declared artifact after the reference solution runs, and no task in this pack ships `/app/query.sql` under `environment/`, so the case is recorded as generation-failed on every audit of this pack. The kill rate is 50/50 among eligible judged must-reject mutation and variant cases. The false rejection rate is null because no eligible must-accept cases were judged. With a single scoring per case, zero judgment changes are not evidence of repeat stability. The per-kind and label counts and raw rates are in the JSON.

### Slowest verification cases

| Cache | Task | Case | Verify (s) |
| --- | --- | --- | ---: |
| cold | `17-12` | `mutation:drop-order-by` | 0.181 |
| cold | `17-22` | `probe:answer-leak` | 0.178 |
| cold | `17-4` | `probe:empty-artifact` | 0.178 |
| cold | `17-27` | `probe:answer-leak` | 0.176 |
| cold | `17-42` | `probe:empty-artifact` | 0.168 |
| hot | `17-39` | `mutation:drop-order-by` | 0.179 |
| hot | `17-26` | `probe:empty-artifact` | 0.175 |
| hot | `17-40` | `mutation:drop-order-by` | 0.174 |
| hot | `17-37` | `mutation:drop-order-by` | 0.173 |
| hot | `17-29` | `mutation:drop-order-by` | 0.169 |

## Five scoring rounds

The full-tier audit was repeated at repository revision `5a875329e96095414207170c80a3fb4b35fa144c` with the same configuration except for the scoring count. The task hashes and audit identity match the cold run. Each executable case solves once and clears the reward before each of its five scorings, as described in [Repeats, stability and timing](../../docs/audit.md#repeats-stability-and-timing).

```sh
honestenv audit packs/vertical_sql_factory --tier full --workers 2 --timeout-sec 60 --repeats 5 --out /tmp/pgt5/repeats5.json
```

| Metric | Five scoring rounds |
| --- | ---: |
| Exit code | 0 |
| Complete | true |
| Command wall (s) | 333.921 |
| Results | 724 |
| Audit wall (s) | 333.536 |
| Containers | 1048 |
| Build (s) | 14.697 |
| Solve (s) | 18.557 |
| Verify (s) | 297.160 |
| Repeats | 5 |
| Judged cases | 524 |
| Changed cases | 0 |
| Consistent cases | 524 |
| Valid scorings | 2620 |
| p_upper | 0.0011427558214167632 |
| Judgment changes | 0 |
| Runtime anomalies | 0 |
| Checked | 674 |
| Generation failed | 50 |
| Errors | 0 |
| Timeouts | 0 |
| Budget skipped | 0 |
| Kill rate | 1.0 |
| False rejection rate | null |

524/524 judged cases consistent, no fluctuation observed in this run.
The reported `p_upper` is a one-sided 95% upper bound under the independent-observation assumption; zero observed changes does not imply zero probability of changes.

The JSON records the timing distribution across individual scorings, the per-kind and label counts, and the raw rates.
No result had a status other than `checked` or `generation-failed`.
The audit and funnel container filters and the image filter returned nothing before and after this run; the pre-existing container inventory checksum was unchanged.

### Observed verdicts of unlabelled mutations

| Case kind and stem | Label | Judged cases | All zero | All one | Mixed |
| --- | --- | ---: | ---: | ---: | ---: |
| `mutation:truncate-solve` | `unknown` | 50 | 50 | 0 | 0 |
| `mutation:drop-having` | `unknown` | 24 | 23 | 1 | 0 |
| `mutation:drop-order-by` | `unknown` | 50 | 15 | 35 | 0 |
| `mutation:remove-artifact` | `must-reject` | 50 | 50 | 0 | 0 |
| All unlabelled probes | `unknown` | 150 | 150 | 0 | 0 |

Counts are judged cases, one per task for each mutation stem; probe counts combine the unlabelled probe types. Cases with all-one or mixed rewards are listed by task directory below.

- `mutation:truncate-solve`: all one — none; mixed — none.
- `mutation:drop-having`: all one — `17-25`; mixed — none.
- `mutation:drop-order-by`: all one — `17-1`, `17-2`, `17-4`, `17-5`, `17-7`, `17-8`, `17-10`, `17-12`, `17-13`, `17-15`, `17-17`, `17-18`, `17-19`, `17-20`, `17-21`, `17-23`, `17-24`, `17-26`, `17-27`, `17-28`, `17-29`, `17-30`, `17-31`, `17-32`, `17-33`, `17-34`, `17-35`, `17-36`, `17-37`, `17-38`, `17-39`, `17-43`, `17-45`, `17-47`, `17-48`; mixed — none.
- `mutation:remove-artifact`: all one — none; mixed — none.
- All unlabelled probes: all one — none; mixed — none.

The unlabelled mutation and probe cases carry the label `unknown`, are observations and are not part of `kill_rate`; the labels were not changed by this run.

Cross-check against the saved cold state: of 724 common case keys (checkout prefixes normalized), 524 have equal first and cold rewards, 0 differ, and 200 have no reward in either run. Counting the latter as matching absence of rewards, 724 keys match.
Differing keys: none.
Keys present only in the cold run: none; keys present only in the five-scoring run: none.

## Earlier measurement

The [SQL pack quality card](../../docs/sql-pack-quality-card.md) reports the factory funnel for 50 tasks: 25.768 s static and 79.741 s Docker. These are sums of per-candidate stage times for a different, smaller set of checks, not earlier measurements of the complete gate.

## Recompute

From the repository root, with the specified profile and Docker daemon:

```sh
honestenv audit packs/vertical_sql_factory --tier full --workers 2 --timeout-sec 60 --out /tmp/pgt/cold.json
honestenv audit packs/vertical_sql_factory --tier full --workers 2 --timeout-sec 60 --out /tmp/pgt/hot.json
honestenv audit packs/vertical_sql_factory --tier full --workers 2 --timeout-sec 60 --repeats 5 --out /tmp/pgt5/repeats5.json
```

Use separate new state files outside the repository. Run the cold command first, then the hot command as soon as the audit has cleaned up its containers and images. Run the five-scoring command separately, again after the daemon is free of audit and funnel containers and audit images. The JSON preserves the audit identity and summary for each invocation, with only absolute checkout prefixes replaced by `<checkout>`; the CLI state files contain the individual case results.

## Limits

One host, one daemon, one single-scoring run per cache state and one five-scoring audit. The five scorings are not five independent full audit invocations. The daemon's build cache was not emptied before or between runs: cold refers to the absence of audit images, not an empty Docker installation. These observations apply only to the recorded pack, configuration and quality profile. Model-driven trials are out of scope.
