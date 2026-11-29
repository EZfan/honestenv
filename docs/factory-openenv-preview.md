# Factory and OpenEnv preview

The single-domain SQL factory generates deterministic specifications, materializes window aggregation and grouped top-k tasks, and checks independent fixed and parameter-derived fixtures. `funnel(seed, count, workdir, checkpoint)` records each stage and candidate atomically, with structured exclusions and timing. It deduplicates, materializes, runs static gates, checks oracle and nop in Docker twice, checks reward stability and assigns splits grouped by template and family. Accepted tasks still require semantic review; the derived fixture is packaged in the verifier and is not secret from someone inspecting the task.

The OpenEnv 0.15 entry points run the static incremental checks and, by default, the early-exit and empty-artifact probes through the Docker runner. Unavailable Docker produces SKIP with evidence. Injected probe callables remain supported. See `experiments/w29y` for the actual funnel and OpenEnv validation results.

Not yet done: model trial calibration, templates in multiple domains, and Hugging Face publication. Template and family splitting is preliminary, not evidence of generalization across independently audited templates or structures. OpenEnv 0.15.0 Harbor validation does not load third-party entry points, and the pilot lacks its trusted contract; the CLI report and separate direct plugin results are recorded in the log.
