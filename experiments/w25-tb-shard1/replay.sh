#!/bin/bash
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -euo pipefail
cd "$(dirname "$0")"
export DOCKER_HOST=${DOCKER_HOST:?Set DOCKER_HOST}
docker info --format 'Docker daemon: {{.Name}}'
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
