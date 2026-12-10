# Same-domain rule probes

These probes extend a2's machine-session rules with three cumulative rules. Each uses the byte-identical a2 generator and the same input and output formats.

| Probe | Static checks | Reference | Missing output | Naive | Without rule 10 | Without rule 11 | Without rule 12 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| m10 | pass | 1 | 0 | 0 | 0 | — | — |
| m11 | pass | 1 | 0 | 0 | 0 | 0 | — |
| m12 | pass | 1 | 0 | 0 | 0 | 0 | 0 |

The reference and negative cases ran locally against `/app`, using each task's generator and `tests/verify.py /app/sessions.json`. For each rule variant, the corresponding rule's post-processing block was removed from a temporary copy of the reference solution; all other blocks remained. A verifier success counts as 1 and a failure as 0. Static checks used `honestenv check <task> --static-only` and passed schema, lint, and factory checks. Docker gates were not run because Docker is unavailable.

Model measurement: not run, no local model endpoint.
