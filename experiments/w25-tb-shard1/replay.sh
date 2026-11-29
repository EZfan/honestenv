#!/bin/bash
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -euo pipefail
cd "$(dirname "$0")"
export DOCKER_HOST=unix:///Users/wangcai2/.colima/honestenv/docker.sock
[[ "$(docker info --format '{{.Name}}')" == *honestenv* ]] || exit 1
shasum -a 256 -c source-sha256.txt
if [[ -e results ]]; then
  if [[ -e results-prev-20261129b ]]; then
    backup=results-prev-20261129b-$(date +%Y%m%d%H%M%S)
  else
    backup=results-prev-20261129b
  fi
  cp -R results "$backup"
fi
python3 run.py "$@"
python3 probe.py "$@"
