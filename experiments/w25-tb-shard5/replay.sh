#!/bin/bash
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -euo pipefail
cd "$(dirname "$0")"
export DOCKER_HOST=unix:///Users/wangcai2/.colima/honestenv/docker.sock
[[ "$(docker info --format '{{.Name}}')" == *honestenv* ]]
shasum -a 256 -c source-sha256.txt
if [[ -e results ]]; then
  if [[ ! -e results-prev-20261129b ]]; then
    cp -R results results-prev-20261129b
  else
    archive="results-prev-$(date +%Y%m%d-%H%M%S)"
    cp -R results "$archive"
  fi
fi
python3 run-round2.py
python3 probe.py sqlite-with-gcov vulnerable-secret sparql-university video-processing sanitize-git-repo train-fasttext torch-pipeline-parallelism schemelike-metacircular-eval tune-mjcf winning-avg-corewars torch-tensor-parallelism
