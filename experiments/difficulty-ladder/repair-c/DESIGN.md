# Repair rung C design

## Hypothesis

A larger implementation takes more terminal turns to inspect under a fixed 4,000-character output window. More deviations take more turns to identify and correct. Vary source length and deviation count relative to b3, holding the fixture scale, performance defect and evaluation protocol fixed except for the increased completion budget and fixed hash seed.

| Probe | Planned variation | Source lines | Deviations | Maximum changed lines |
| --- | --- | ---: | ---: | ---: |
| c1 | Source length only | 350 ± 15 | 10 | 20 |
| c2 | Deviation count only | 250 ± 15 | 15 | 25 |
| c3 | Both | 350 ± 15 | 15 | 25 |

The domains differ, so the comparison is directional, not a randomized estimate of the causal effects of either variable.

| Probe | Domain | Actual source lines / deviations / changed lines | Deviations |
| --- | --- | --- | --- |
| c1 | Rainfall monitoring | 365 / 10 / 19 | Deduplication cost, duplicate selection, normalization, case folding, status, station exclusion, units, rounding, heavy-rain threshold, ranking |
| c2 | Museum sessions | 261 / 15 / 24 | Deduplication cost, duplicate selection, normalization, case folding, status, category exclusion, time units, duration cap, visitor cap, rounding, long and busy thresholds, condition, workload, ranking |
| c3 | Bicycle network | 356 / 15 / 24 | Deduplication cost, duplicate selection, normalization, case folding, status, station exclusion, duration rounding and cap, distance units, long and peak thresholds, pass class, loop, rounding, ranking |

Changed lines count both additions and deletions. Multiple deviations may share a line.

## Controls

Each visible input contains 200,000 deterministic filler records, shuffled with seed 0, and ten targeted records. Each hidden input has nine targeted records, including repeated identities. The public smoke test uses one simple record that produces the same output before and after repair. No large input is committed; the generator supports `--records N`, default 200000. All three programs scan a materialized set as a list for deduplication, with quadratic cost on unique identities; the reference changes this to set membership. All three performance-only variants timed out at 60 seconds; the reference executions took 0.689, 0.776 and 0.978 seconds.

In all three probes, the case-folding deviation masks the exclusion deviation on `Straße`: lowercasing fails to turn sharp s into ss, so exclusion cannot reject the record even when the exclusion rule is otherwise correct. Compare that input under the full repair, each of the two single-deviation variants, and the pair. Other rules are exercised by the targeted records, including full-width labels, exact thresholds, duplicate identities and rank ties. Every single-deviation variant must score zero.

The verifier checks hashes of visible input, specification and smoke test before checking the output, the unchanged smoke test, and fresh visible and hidden executions. The artifacts are the repaired program and output. The environment sets `PYTHONHASHSEED=0`. All 40 single-deviation variants received zero reward. Each reference received 1.0 and each empty and naive baseline received 0.0. Three implementations derived from only the instructions, specification and visible input matched all nine comparison outputs byte for byte.

## Budget and resources

Three trials per probe; temperature 0, seed 0, at most 30 turns, 2,048 completion tokens per turn, 4,000 output characters and a 60-second timeout per command. Identical-command early stopping is disabled. A probe qualifies only with at most two successful trials. This reply cap differs from rung B's original 512 tokens. The experimental run starts after the separate reply-cap comparison ends. No task is measured before the gates and independent implementation comparison pass.

The original trial records remain in the raw archive. The public copies normalize the served model identifier and the local daemon socket name to descriptive labels. Trial commands, outputs, rewards and timing are retained.

Schema 1.4; separate verifier, 60-second timeout; agent timeout 120 seconds, user `agent`; no network; 1 CPU, 512 MB memory, 1,024 MB storage. Python 3.12 standard library only. The base image is pinned by digest.
