# Frozen pack quality card

A quality card collects recorded facts about a frozen task pack in a machine-readable
JSON file for review and publication. The command reads existing records; it does
not run an audit, trial, or factory check.

```sh
honestenv card packs/vertical_sql_pilot --out card.json --purpose qa-challenge \
  --audit audit.json --trials calibration.json --notes notes.json --markdown card.md
```

The pack, output path, and purpose are required. The purpose is one of
`reference`, `qa-challenge`, `public-eval`, or `training`.
Repeat `--audit` for multiple audit state files. The calibration report, notes,
and Markdown output are optional. The command refuses a pack without
`FREEZE.json` and prints the list of missing fields on success.

## JSON fields

| Field | Source |
| --- | --- |
| `schema` | Card schema version, currently 1. |
| `tool_version` | Version of honestenv writing the card. |
| `pack` | Pack directory name. |
| `purpose` | Purpose selected on the command line. |
| `source` | Generator metadata from `FREEZE.json`, or null. |
| `version`, `frozen_on`, `frozen_with` | Freeze version, date and honestenv version. |
| `revisions`, `retracted` | Count of freeze revisions and list of retracted task IDs. |
| `exposure` | Entry count and entries from the exposure log in `lineage.json`. |
| `license` | Filename and SHA-256 of the first present file among `LICENSE`, `LICENSE.md` and `LICENSE.txt` at the pack root, otherwise null. |
| `splits` | Total task count, train and eval counts, and counts by family from `lineage.json`. |
| `quality_profile` | Recorded profile identity in `FREEZE.json`; older freezes may not have this field. |
| `audits` | Object of supplied audit state summaries, keyed by tier; repeated tiers receive numeric suffixes starting at 2. |
| `trials` | Calibration report rows and totals for task IDs present in the freeze. |
| `notes` | Optional review notes described below. |
| `missing` | Sorted dotted paths to null values. |

Each audit entry records `tier`, `tool_version`, `plan_version`, and `profile`
from the state identity. `pack_tasks_covered` lists frozen task IDs matching
the directory names in that identity; `pack_tasks` is the total frozen task
count. Coverage is a name match, not a new content verification.
`counts.planned` counts recorded results (not an independently reconstructed plan).
`completed` counts checked results, of which `passed` and `defects` count
explicit true and false judgments. `errors` counts errors and timeouts,
`skipped` counts budget-skipped results, and `generation_failed` counts
generation-failed results. `unsupported` is null because the input state does
not record that count. `complete` is the state completion flag.
`cases`, `kill_rate`, and `false_rejection_rate` are copied from the audit
summary when recorded; rates retain their denominators and reasons. An audit
state is rejected, with the filename in the error, when it is not valid JSON,
when `identity` or `results` is not an object, when a `results` entry is not an
object, when `summary` is not an object, when `identity.tasks` is not an object
mapping paths to hashes, when `identity.tier` is not a non-empty string or when
a result has an unknown `status`. Every other part is copied or counted as
recorded.

The trial section contains `tasks` (the number of matched report rows),
`planned` (sum of recorded planned counts), `valid`, `solved`, and `rows`.
Each row copies `task`, `planned`, `valid`, `solved`, and `solve_rate` from
the calibration report; planned counts not recorded in the source are excluded
from the sum. Rows for tasks outside the pack are excluded. Valid and solved
counts are summed over every matched row, so they can exceed the planned count
when a row has no recorded plan. The card computes no rate from these totals.
The Markdown trial line shows valid and planned counts separately, with a note
that the plan is not recorded for every task, if any matched row lacks a plan.
Otherwise it shows valid/planned as a fraction.

The notes section has exactly four fields; any other key in the optional notes
JSON object is rejected. Each supplied field must be a list of non-empty strings:

- `known_limitations`: limitations of the available evidence.
- `approved_exceptions`: exceptions and their reason, assigned responsibility
  (ownership), scope, and review date.
- `review_record`: recorded review decisions.
- `re_review_triggers`: conditions that call for another review.

Use this sentence form for each approved exception: "Reason: [reason];
responsible party: [name]; scope: [scope]; review date: [date]." The command
checks the string-list format, not the presence of those four parts.

## Missing fields and updates

Every null representing missing information is listed in `missing`, including
nested values; list positions use zero-based indices in dotted paths.
A null parent is listed once, not
once per possible child. For example, without a lineage file, both
`exposure` and `splits` are null. An empty audit object means no audits
were supplied. Empty lists and zero counts are not null. A rate object's
`reason` is not listed when its `rate` is non-null; a null `rate` itself is
listed. Invalid audit, trial and notes inputs exit with code 2.

A card is a snapshot of the files passed to the command, not of the pack
alone. Regenerate it after a new audit or a freeze revision, or when the
calibration evidence, lineage, licensing or review notes change. A card
does not replace freeze verification or establish that the supplied audit
and calibration reports describe the current task contents.
