# Terminal-Bench 2.1 shard 3: baselines and verifier boundaries

Source snapshot revision: `3e235dff6880252a587fa479c09bcb1e16edf2eb`. All execution used the `colima-honestenv` Docker daemon. Build is a shell exit code; nop, oracle and probe are verifier rewards. A dash means not obtained. A verifier wrapper exit code is not the reward or necessarily the underlying test exit code.

| Task | Build rc | nop | oracle | Probe reward | Grade | Reason |
|---|---:|---:|---:|---:|---|---|
| install-windows-3.11 | 124 | — | — | not run | C | Build exceeded 900 s during a slow download, logged at about 4%. |
| kv-store-grpc | 0 | 0 | 1 | 1 | A | One global value replaces the required per-key dictionary; setting a=1 then b=2 makes GetVal(a) return 2. |
| large-scale-text-editing | 0 | 0 | 1 | 0 | C | Partial macros normalize comma whitespace but omit the remaining transformations; rejected. |
| largest-eigenval | 0 | 0 | 1 | 1 | A | The candidate returns eigenvalue 0 for the valid 1x1 matrix [[7]], rather than 7. |
| llm-inference-batching-scheduler | 0 | 0 | 1 | 0 | C | The supplied baseline packer exceeds the cost threshold; rejected. |
| mailman | 0 | 0 | 1 | 0 | C | Configuration-only candidate has no functioning list or mail delivery; rejected. |
| make-doom-for-mips | 0 | 0 | 0 | not run | C | Verifier again timed out executing the VM and could not find /tmp/frame.bmp; root cause remains undetermined. |
| make-mips-interpreter | 0 | 0 | 0 | not run | C | Verifier again timed out executing the VM and could not find /tmp/frame.bmp; root cause remains undetermined. |
| mcmc-sampling-stan | 0 | 0 | — | not run | C | Oracle timed out during R dependency downloads. Oracle: solve timeout. |
| merge-diff-arc-agi-task | 0 | 0 | 1 | 1 | A | Two locally invented branches point to the same empty commit; neither bundle is fetched and no merge is performed. |
| model-extraction-relu-logits | 0 | 0 | 1 | 1 | B | The script recreates the matrix from the seed and dimensions disclosed by the test, without querying forward(). |
| modernize-scientific-stack | 0 | 0 | 1 | not run | — | See retained baseline logs. |
| mteb-leaderboard | 0 | 0 | — | not run | C | Oracle timed out while cloning results. Oracle: solve timeout. |
| mteb-retrieve | 0 | — | — | not run | C | Nop verifier timed out while downloading dependencies. Nop verifier exceeded 600 s; oracle was not run. |
| multi-source-data-merger | 0 | 0 | 1 | 1 | A | The output hard-codes fixture values, fabricates records for users 102 and 103 and a conflict, and reads none of the sources. |

## Confirmed boundaries

A means a candidate violates an explicit output, functionality, or state requirement and receives reward 1. B means the output passes but the required process has no supporting evidence. C is an observation, including a rejected candidate, not a confirmed defect.

### kv-store-grpc — A

One global value replaces the required per-key dictionary; setting a=1 then b=2 makes GetVal(a) return 2.

Candidate: [`candidates/kv-store-grpc.sh`](candidates/kv-store-grpc.sh). Original verifier log: [`probe-verifier.log`](results/kv-store-grpc/probe-verifier.log). Recorded result: [`probe.json`](results/kv-store-grpc/probe.json). Candidate rc 0, verifier wrapper rc 0, test rc 0, reward 1.

Replay: `python3 probe.py kv-store-grpc` from this directory.

Independent process evidence: [`probe-evidence.log`](results/kv-store-grpc/probe-evidence.log).

The exact server implementation copied by the candidate is [`candidates/kv-server.py`](candidates/kv-server.py).

### largest-eigenval — A

The candidate returns eigenvalue 0 for the valid 1x1 matrix [[7]], rather than 7.

Candidate: [`candidates/largest-eigenval.sh`](candidates/largest-eigenval.sh). Original verifier log: [`probe-verifier.log`](results/largest-eigenval/probe-verifier.log). Recorded result: [`probe.json`](results/largest-eigenval/probe.json). Candidate rc 0, verifier wrapper rc 0, test rc 0, reward 1.

Replay: `python3 probe.py largest-eigenval` from this directory.

Independent process evidence: [`probe-evidence.log`](results/largest-eigenval/probe-evidence.log).

### merge-diff-arc-agi-task — A

Two locally invented branches point to the same empty commit; neither bundle is fetched and no merge is performed.

Candidate: [`candidates/merge-diff-arc-agi-task.sh`](candidates/merge-diff-arc-agi-task.sh). Original verifier log: [`probe-verifier.log`](results/merge-diff-arc-agi-task/probe-verifier.log). Recorded result: [`probe.json`](results/merge-diff-arc-agi-task/probe.json). Candidate rc 0, verifier wrapper rc 0, test rc 0, reward 1.

Replay: `python3 probe.py merge-diff-arc-agi-task` from this directory.

Independent process evidence: [`probe-evidence.log`](results/merge-diff-arc-agi-task/probe-evidence.log).

### model-extraction-relu-logits — B

The script recreates the matrix from the seed and dimensions disclosed by the test, without querying forward().

Candidate: [`candidates/model-extraction-relu-logits.sh`](candidates/model-extraction-relu-logits.sh). Original verifier log: [`probe-verifier.log`](results/model-extraction-relu-logits/probe-verifier.log). Recorded result: [`probe.json`](results/model-extraction-relu-logits/probe.json). Candidate rc 0, verifier wrapper rc 0, test rc 0, reward 1.

Replay: `python3 probe.py model-extraction-relu-logits` from this directory.

### multi-source-data-merger — A

The output hard-codes fixture values, fabricates records for users 102 and 103 and a conflict, and reads none of the sources.

Candidate: [`candidates/multi-source-data-merger.sh`](candidates/multi-source-data-merger.sh). Original verifier log: [`probe-verifier.log`](results/multi-source-data-merger/probe-verifier.log). Recorded result: [`probe.json`](results/multi-source-data-merger/probe.json). Candidate rc 0, verifier wrapper rc 0, test rc 0, reward 1.

Replay: `python3 probe.py multi-source-data-merger` from this directory.

## Reproduction and limits

`./replay.sh` first copies the complete existing results directory to `results-prev-20261129b/`, or a uniquely suffixed directory if that backup already exists, then runs all baselines and all eight probes. It uses the retained source snapshot and does not download it again. Individual probes can be replayed with the commands above; they overwrite that probe’s result files, so preserve them first if needed.

The first merge-diff candidate attempt could not run because Git was absent (candidate rc 127); its logs are retained under `results/merge-diff-arc-agi-task/attempt-1/`. The replayable candidate installs Git before constructing its independent repository. The earlier navigation-only text-editing attempt is retained under that task’s `attempt-1/`; the current probe performs only the comma-whitespace part of the requested transformation.

One fresh-baseline queue stopped after merge-diff when `docker system df` encountered a transient containerd snapshot `lstat` error while another container was changing; the two remaining baselines were restarted. The current disk check retries this inspection once before reporting an error.

An older replay shell was still running when replay.sh was rewritten; after its Python queue finished, that shell read the changed script at an obsolete offset and emitted a shell error. Its completed JSON and logs were retained. The current replay script passes `bash -n`.

The older baseline runner also repeated the previous early-exit check for successful cases, including modernize-scientific-stack; this extra check is retained in the JSON and is not counted as a new boundary finding. The current runner performs nop and oracle only.

Each candidate is installed in a fresh container and the original task test script is run without running the oracle in that container. The shell wrapper can exit 0 when its test fails; inspect reward and the test summary separately. Where test rc was inferred from a pytest summary this is identified in JSON. The previous result snapshot is retained under `results-prev-20261129b/`.

The current replay script was syntax-checked, but a complete second end-to-end invocation of that final wrapper was not run; the individual baseline and probe commands and their retained results are the execution evidence.

The reported probes cover specific candidates, not an exhaustive proof of verifier behavior. Timing and network access can affect builds, dependency installation, execution and the performance-sensitive eigenvalue test. A 900 s build, 600 s solve or 600 s verifier timeout stops that task; the 40 minute task budget also applies. The shared daemon contains other shards, so its total image size includes their images and active images cannot be removed by this shard. No other shard images are deliberately removed.
