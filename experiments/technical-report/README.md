# Technical report audit counts

The [method and results report](../../docs/technical-report.md) records the checkout and exact full-tier audit commands. Both commands exited 0.
`audit-summary.json` is a machine-independent projection of their state JSON. It omits absolute case keys and candidate details.

For each run, count `results` values by `status` and `label` (use "unlabeled" when absent).
Count labels separately for values with `kind == "mutation"`.
Collect the `rewards` arrays for the selected case names and copy `summary.totals`. Exit codes come from the shell.
Wall seconds measure the original invocation and will vary on repetition.
