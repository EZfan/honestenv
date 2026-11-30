#!/bin/sh
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -eu
cd "$(dirname "$0")"
export DOCKER_HOST=${DOCKER_HOST:?Set DOCKER_HOST}
docker info --format 'Docker daemon: {{.Name}}'
backup=results-prev-20261129b
if [ -e "$backup" ]; then backup="results-prev-$(date +%Y%m%d%H%M%S)"; fi
cp -R results "$backup"
shasum -a 256 -c source-sha256.txt
python3 -c 'import pathlib,shutil; p=pathlib.Path("results"); shutil.rmtree(p); p.mkdir()'
python3 run.py --all --probes
