# Vertical SQL factory quality card

50 tasks; template 0: 26, template 1: 24; train: 40, eval: 10.
Parameter ranges: window 10-362; threshold 85-9830; k 1-4.

Funnel statistics below are generated from the recorded checkpoint; seconds are sums of per-candidate stage times.

| Stage | Input | Passed | Exclusions by reason | Seconds |
| --- | ---: | ---: | --- | ---: |
| generate | 50 | 50 | {} | 0.000 |
| deduplicate | 50 | 50 | {} | 0.004 |
| materialize | 50 | 50 | {} | 0.026 |
| static | 50 | 50 | {} | 25.768 |
| docker | 50 | 50 | {} | 79.741 |
| stability | 50 | 50 | {} | 0.000 |
| split | 50 | 50 | {} | 0.000 |

Docker case duration sums (two verifier repeats per case): oracle 25.494 s; nop 25.504 s.

Limitations: one domain and two templates; fixed examples plus parameter-derived examples; only two sampled tasks per pack were tested with one local model ([calibration report](difficulty-calibration.md)); no model matrix is available; no model matrix. Parameter-derived examples are bundled in the verifier and are not secret from readers of the task directory.
