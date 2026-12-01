Implement the task below independently, using only the provided instruction and fixture files in the current working directory. Do not inspect files outside this directory, consult other implementations, or use the network. Use Python 3.12 standard library only. Write your solution as implementation.py and run it from the current directory. Treat input and output paths beginning with /app/ in the task as filenames in the current directory. Do not modify input files. Check the numbered rules yourself before finishing. The task follows verbatim.

# Resolve layered application profiles

Read /app/defaults.json (a canonical settings object), /app/aliases.json (maps alternate setting keys to canonical keys) and /app/profiles.json (array of objects with name, revision, parent, enabled, owner, emergency, settings, locks). Profile names are distinct after normalization except revisions, which have distinct integer revision values for each normalized name. Parent is a profile name or empty; parent links between selected profiles have no cycles. Owner, emergency, enabled and boolean settings are JSON booleans. Locks is a list of canonical keys. Settings keys are canonical keys or listed aliases; values are null or the same type as the canonical default. Mode is batch or stream, format is json or binary, storage is local or remote; integer settings may be negative.

Apply rules 1–3 globally, then rules 4–16 to each selected enabled profile, resolving its enabled ancestors before the profile itself. A child inherits its parent's final effective settings and lock set, including the results of rules 9–16. The default lock set is empty.

1. Normalize both name and parent by stripping surrounding whitespace and lowercasing.
2. Keep the greatest numeric revision for each normalized name before filtering.
3. Exclude disabled selected profiles. An absent or disabled parent is treated as no parent, irrespective of that parent's ancestors.
4. Inherit a copy of an enabled parent's final effective settings and locks; profiles without such a parent start from defaults and an empty lock set.
5. Canonicalize settings keys using aliases. If both a canonical key and its alias occur in the same settings object, the canonical entry wins, including null. If multiple aliases map to one key and no canonical key occurs, the lexicographically largest alias wins.
6. Apply the resulting overrides to inherited settings. Null resets a key to its value in defaults; it does not restore the parent's value.
7. An inherited locked setting cannot be overridden except by a profile with both owner and emergency true; even such profiles may never override an inherited lock on mode. Apply this check before the null reset.
8. After processing overrides, add the profile's locks to inherited locks. Locks constrain explicit overrides in descendants, not the automatic adjustments below.
9. Clamp workers to an integer from 1 through 8 in batch mode, or 1 through 4 in stream mode; an emergency owner may use up to 6 in stream mode.
10. Clamp retries to 0 through 5 in batch mode or 0 through 2 in stream mode; if audit is true, require at least one retry.
11. Clamp timeout to 10 through 120. Raise it to at least five times the adjusted workers. For remote storage raise it further to at least 40.
12. Disable cache when storage is remote, except an emergency owner in batch mode may retain the inherited or overridden cache flag. Also disable cache whenever audit is true and format is binary, regardless of that exception.
13. If adjusted cache is false, set cache_mb to zero. Otherwise clamp cache_mb to 8 through 16 times adjusted workers.
14. Clamp batch_size to 1 through 200 in batch mode or exactly 1 in stream mode. In batch mode with more than four adjusted workers, require at least 20.
15. Compression is disabled for binary format except when storage is remote and audit is false. Checksum is forced true if compression is enabled or audit is true.
16. Trace is forced true when audit is true unless mode is stream and storage is remote. It is forced false in the latter audit case and otherwise retains its flag. Produce each enabled profile's final adjusted settings and the sorted list of its accumulated locks.

Write /app/profiles-effective.json as an object whose keys are normalized enabled profile names sorted ascending. Each value is an object with keys "settings" (all canonical keys sorted ascending) and "locks" (sorted lexicographically). Use compact JSON without whitespace or trailing newline. Do not modify inputs.
