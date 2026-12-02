# Quality profile v2

A quality profile describes a versioned set of audit checks, their coverage,
judgment thresholds and exception policy. The built-in profile is named
`honestenv-core`, version 2. It describes the existing audit; it does not
select or configure the cases.

## Coverage

Static checks run in this order:

- `schema`
- `lint`
- `baseline`

Docker baseline cases: `nop`, `tests-precreate`.

Docker probe stems:

- `early-exit`
- `empty-artifact`
- `hardcoded-from-tests`
- `reward-permission`
- `answer-leak`
- `network-policy`

Docker mutation stems:

- `truncate-solve`
- `remove-artifact`
- `restore-artifact`
- `boundary-nudge`
- `drop-order-by`
- `drop-having`

Case generation depends on the task; not every stem applies to every task.
Generation-failed sentinel names are not independent check families.
Full audits combine static and Docker coverage.

## Judgments and thresholds

- `must-reject`: passes when every reward is 0.
- `must-accept`: passes when every reward is 1.
- `unknown`: observations have no required reward judgment.
- `generation-failed`: no candidate judgment is available.

Exit 0 requires a complete audit. Generation-failed results are allowed;
checked results must pass or have no required judgment and no explicit
failure, with zero verifier exit codes and no missing rewards. The default repeat count is one.
Version 2 approves no exceptions.

## Identity and provenance

```sh
honestenv profile
honestenv profile --digest
```

The first command prints JSON; the second prints only its digest. The digest
is SHA-256 of the profile without the digest field, serialized as UTF-8
canonical JSON with sorted keys, ASCII escaping and compact separators.
It changes when the serialized description changes, including the version.
Audit state records its name, version and digest in `identity.profile`.
New and revised `FREEZE.json` manifests record them in `quality_profile`;
verification also accepts older manifests without that field.

The profile describes checks, not a certification of any task. A passing audit
is the result of one run under this profile, not a guarantee of task quality.
