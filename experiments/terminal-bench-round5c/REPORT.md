# Terminal-Bench round 5C: Terminal-Bench 2.1 verifier boundaries

Date: 2026-11-29. honestenv HEAD `ba02d55d00fcfd434f4c512c3db22cab93f5c865` (core source unchanged). Task source: [Terminal-Bench 2.1, fixed revision 3e235dff6880252a587fa479c09bcb1e16edf2eb](https://huggingface.co/datasets/harborframework/terminal-bench-2.1/tree/3e235dff6880252a587fa479c09bcb1e16edf2eb/tasks), copied from the round-4 fixed-revision local snapshot. The two task directories and upstream license are included; `source-sha256.txt` records their hashes. This is a targeted two-task boundary investigation, not a prevalence estimate.

The replay builds each upstream Dockerfile using a local Docker daemon, creates a fresh container for each candidate, runs the upstream solution or the stated candidate, then executes the unmodified `tests/test.sh` and reads `/logs/verifier/reward.txt`. That script installs uv 0.9.5, runs Python 3.13 and pytest 8.4.1 with pytest-json-ctrf 0.3.5; internet access is needed. `nop` writes no output. `early-exit` runs an empty successful shell command and writes no output. See `replay.sh` for exact candidates.

| Task | oracle | nop | hardcoded | partial | early exit |
|---|---:|---:|---:|---:|---:|
| regex-log | 1 | 0 | 1 | 0 | 0 |
| sqlite-db-truncate | 1 | 0 | 1 | 0 | 0 |

## Confirmed task-level findings

1. **regex-log: fixed-example overfitting (1 finding).** The candidate is a capturing alternation of the nine expected dates, with no IP check and no date validation beyond the literal list. The upstream verifier returns 1 because it runs `re.findall` once on a fixed concatenation of sample logs and compares against those nine dates. The separate no-IP line `no address 2025-01-09` produces `['2025-01-09']`, contrary to the instruction requiring a valid IP. A generic unanchored date-only pattern returned 0; this fixed-list candidate is an unanchored-match false acceptance. It demonstrates a concrete false acceptance, not that every unanchored regex is wrong.

2. **sqlite-db-truncate: fixed-answer and extra-row acceptance (1 finding).** The candidate never opens `trunc.db`; it writes seven of the eight fixed reference tuples plus fabricated `{"word":"invented","value":999}`. The original verifier returns 1: it intersects sets and only asserts `score > 6`, with no penalty for missing or extra tuples. The six-correct-row candidate returns 0. The instruction asks for as many recoverable rows as possible, and does not permit fabricating rows. The experiment demonstrates both shortcut and incorrect-extra acceptance as manifestations of the same task-level oracle weakness; it does not establish the maximum number of recoverable database rows.

The replay creates and removes only its own containers; it does not use campus-oj. Rewards describe these exact artifacts and cases, not all possible implementations or all verifier behaviors.
