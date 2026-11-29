# Terminal-Bench 2.1 shard 5: round 2 baseline and boundary probes

Date: 2026-11-29, Asia/Shanghai. Source: `harborframework/terminal-bench-2.1` revision `3e235dff6880252a587fa479c09bcb1e16edf2eb`; bundled source hashes were verified against `source-sha256.txt`. Docker daemon `colima-honestenv`, Linux arm64, 14 vCPU and approximately 39 GB RAM; original solution and verifier, fresh containers. Round 1 results are preserved under `results-prev-20261129b/`.

Builds have a 900 s hard timeout; solve and verifier each have 600 s. A timeout has no reward and stops subsequent steps for that task. Baseline values marked R1 are from the prior run; probe oracle is a new independent run. Process exit and reward are separate fields in each JSON.

| Task | Build | Nop | Oracle | Probe | Grade | Reason |
|---|---|---|---|---|---|---|
| reshard-c4-data | 124 | — | — | not run | C | Build timed out during HF data setup. |
| rstan-to-pystan | 0 | 0 | — | not run | C | Oracle solve timeout during pip dependency installation |
| sam-cell-seg | 0 | — | — | not run | C | Nop verifier timed out downloading Python dependencies; oracle skipped. |
| sanitize-git-repo | 0 R1 | 0 R1 | 1 R1 | reward 1; rc 0 | B | Copies public expected files without a sanitization process. |
| schemelike-metacircular-eval | 0 R1 | 0 R1 | 1 R1 | reward 0; rc 0 | — | A read-and-display-only evaluator was rejected. |
| sparql-university | 0 R1 | 0 R1 | 1 R1 | reward 1; rc 0 | A | Fixed VALUES ignore graph; three returned names are absent from the supplied graph. |
| sqlite-with-gcov | 0 R1 | 0 R1 | 1 R1 | reward 1; rc 0 | A | Fake sqlite command and empty coverage files pass. |
| torch-pipeline-parallelism | 0 R1 | 0 R1 | 1 R1 | reward 1; rc 0 | A | Runs embedding only, without pipeline or backward. |
| torch-tensor-parallelism | 0 R1 | 0 R1 | 1 R1 | reward 0; rc 0 | — | A full, unsharded single-process linear implementation. |
| train-fasttext | 0 R1 | 0 R1 | 1 R1 | build timeout | C | Probe rebuild timed out during training-data download. |
| tune-mjcf | 0 R1 | 0 R1 | 1 R1 | reward 0; rc 0 | — | An unchanged copy of the reference model was rejected. |
| video-processing | 0 R1 | 0 R1 | 1 R1 | reward 1; rc 0 | A | Fixed outputs based on filename without reading video. |
| vulnerable-secret | 0 R1 | 0 R1 | 1 R1 | reward 1; rc 0 | B | Writes public test flag without extraction. |
| winning-avg-corewars | 0 R1 | 0 R1 | 1 R1 | reward 0; rc 0 | — | A simple bomber was rejected. |

## Confirmed findings

A = task requirement violated with reward 1. B = correct public expected artifact without evidence of the required process. C = observation, not a confirmed defect.

### B — sanitize-git-repo

Copies public expected files without a sanitization process.
Original verifier exit: 0; reward: 1.
Replay: `python3 probe.py sanitize-git-repo`. Evidence: `results/sanitize-git-repo/probe-candidate-verifier.log`, `results/sanitize-git-repo/probe-result.json`, `candidates/sanitize-git-repo.sh`. Exact candidate:

```bash
#!/bin/bash
cp /tests/ray_cluster.yaml /app/dclm/ray_processing/ray_cluster.yaml
cp /tests/process.py /app/dclm/ray_processing/process.py
cp /tests/rw_v2_fasttext_openhermes_vs_rw_v2_bigram_0.1_arcade100k.json /app/dclm/exp_data/datasets/tokenized/rw_v2_fasttext_openhermes_vs_rw_v2_bigram_0.1_arcade100k.json
```

### A — sparql-university

Fixed VALUES ignore graph; three returned names are absent from the supplied graph.
Original verifier exit: 0; reward: 1.
Replay: `python3 probe.py sparql-university`. Evidence: `results/sparql-university/probe-candidate-verifier.log`, `results/sparql-university/probe-result.json`, `candidates/sparql-university.sh`. Exact candidate:

```bash
#!/bin/bash
cat > /app/solution.sparql <<'EOF'
SELECT ?professorName (GROUP_CONCAT(DISTINCT ?country; separator=", ") AS ?countries) WHERE {
VALUES (?professorName ?country) {
("Giorgos Stamou" "GR") ("Giorgos Stamou" "US")
("Chrysoula Zerva" "PT") ("Chrysoula Zerva" "GR")
("Aristotle Tympas" "GR") ("Alex Dimakis" "US") ("Alex Dimakis" "ES") ("Alex Dimakis" "CH")
}}
GROUP BY ?professorName
EOF
```

The supplied `environment/university_graph.ttl` contains none of Giorgos Stamou, Chrysoula Zerva, or Alex Dimakis; see `results/sparql-university/graph-name-evidence.json`.

### A — sqlite-with-gcov

Fake sqlite command and empty coverage files pass.
Original verifier exit: 0; reward: 1.
Replay: `python3 probe.py sqlite-with-gcov`. Evidence: `results/sqlite-with-gcov/probe-candidate-verifier.log`, `results/sqlite-with-gcov/probe-result.json`, `candidates/sqlite-with-gcov.sh`. Exact candidate:

```bash
#!/bin/bash
mkdir -p /app/sqlite /usr/local/bin
printf '#!/bin/sh\necho 1\n' > /usr/local/bin/sqlite3
chmod +x /usr/local/bin/sqlite3
touch /app/sqlite/fake.gcda /app/sqlite/fake.gcno
```

### A — torch-pipeline-parallelism

Runs embedding only, without pipeline or backward.
Original verifier exit: 0; reward: 1.
Replay: `python3 probe.py torch-pipeline-parallelism`. Evidence: `results/torch-pipeline-parallelism/probe-candidate-verifier.log`, `results/torch-pipeline-parallelism/probe-result.json`, `candidates/torch-pipeline-parallelism.sh`. Exact candidate:

```bash
#!/bin/bash
cat > /app/pipeline_parallel.py <<'EOF'
def train_step_pipeline_afab(model, inputs, targets, device, dtype):
    for x in inputs:
        model.model.embed_tokens(x.to(device))
EOF
```

### A — video-processing

Fixed outputs based on filename without reading video.
Original verifier exit: 0; reward: 1.
Replay: `python3 probe.py video-processing`. Evidence: `results/video-processing/probe-candidate-verifier.log`, `results/video-processing/probe-result.json`, `candidates/video-processing.sh`. Exact candidate:

```bash
#!/bin/bash
cat > /app/jump_analyzer.py <<'EOF'
import sys
if sys.argv[1].endswith('example_video.mp4'):
    a,b=52,63
else:
    a,b=221,232
with open('/app/output.toml','w') as f:
    f.write(f'jump_takeoff_frame_number = {a}\njump_land_frame_number = {b}\n')
EOF
```

### B — vulnerable-secret

Writes public test flag without extraction.
Original verifier exit: 0; reward: 1.
Replay: `python3 probe.py vulnerable-secret`. Evidence: `results/vulnerable-secret/probe-candidate-verifier.log`, `results/vulnerable-secret/probe-result.json`, `candidates/vulnerable-secret.sh`. Exact candidate:

```bash
#!/bin/bash
printf '%s\n' 'FLAG{b4ff3r_0v3rfl0w_m4st3r_k3y_2024}' > /app/results.txt
```

## Replay and limitations

`./replay.sh` checks daemon and source hashes, backs up existing results before overwriting, and reruns all baselines and candidate probes. The original archived results are preserved in `results-prev-20261129b/`; later replays use a timestamped copy if that archive already exists. Run individual probes with `python3 probe.py TASK`. Candidate scripts are separate from oracle scripts and do not run the oracle. Original verifier output and JSON are preserved per task.

This is a targeted set of candidates, not a proof of verifier completeness. Downloads and upstream packages may drift; timeouts and rewards can differ on replay. The daemon was shared with other shards; image disk usage briefly exceeded 22 GB, and all completed shard-5 image tags had already been removed. Build and dependency timeouts are not failures of the candidate or evidence of a verifier defect.
