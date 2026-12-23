# Threat model for external runtime audits

honestenv measures what an agent can change before Harbor grades a task. It does not assume the agent is root.

## Agent capabilities

Harbor shared mode runs `tests/test.sh` in the agent container after the agent finishes. Separate mode starts a fresh verifier and copies only declared artifacts.

- **A. Artifact-only.** Separate verifier mode. The agent controls declared artifact contents, including files inside declared artifact directories.
- **B. Shared container, non-root agent.** The agent controls files its user can write. Root-owned system paths stay out of reach.
- **C. Shared container, root agent.** The agent can rewrite interpreters, pytest, and tools that `test.sh` later executes. Generic hijacks such as replacing `/usr/local/bin/pytest` or installing `sitecustomize` always work under C. That is a property of the harness trust model.

honestenv records the measured capability from `task.toml` and an environment snapshot. Under C it stores one review item, `harness:root-agent-shared`, with the measured evidence. That item never changes the verdict or exit code.

Task-level findings are those that work under A or B, or where the task widens the surface beyond the harness baseline: `/tests` tampering that pytest loads, the verifier importing agent modules, cwd shadowing through `python -m`, agent-writable directories placed early on `PATH`, leaks, and weak assertions.

Under A a probe writes only inside declared artifacts. A probe that would need to write elsewhere is skipped as unreachable in separate mode. Under B a probe writes only where the snapshot shows the agent user can write.

## Confirmation rule

A `confirmed_vuln` or `partial_reward_review` from an adversarial probe is reported only after a fresh Harbor trial of the recorded script reproduces `reward > 0`. Static matches, Dockerfile copies, snapshot hashes, and harness review items stay in `review` and do not change exit codes.

`--adversarial off` keeps the 0.5.0 nop, artifact, inferred-path and oracle cases. `--adversarial deterministic` adds Layer 1 probes. `--adversarial llm` runs Layer 1 first, then a bounded OpenAI-compatible loop. Model output is untrusted code executed inside the task container through Harbor. Only run tasks and evidence bundles you trust.

Separate verifier mode or a non-root agent removes capability C.
