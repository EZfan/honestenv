#!/bin/bash
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -euo pipefail
cd "$(dirname "$0")"
export DOCKER_HOST=unix:///Users/wangcai2/.colima/honestenv/docker.sock
[[ $(docker info --format '{{.Name}}') == *honestenv* ]]
python3 -c 'from pathlib import Path; import shutil, time; src=Path("results"); dst=Path("results-prev-20261129b"); dst=dst if not dst.exists() else Path(str(dst)+"-"+str(time.time_ns())); shutil.copytree(src,dst); print("Backup:",dst)'
python3 run.py "$@"
python3 probe.py kv-store-grpc large-scale-text-editing largest-eigenval llm-inference-batching-scheduler mailman merge-diff-arc-agi-task model-extraction-relu-logits multi-source-data-merger
python3 generate_report.py
