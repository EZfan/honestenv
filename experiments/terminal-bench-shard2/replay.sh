#!/bin/bash
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -uo pipefail
cd "$(dirname "$0")"
export DOCKER_HOST=${DOCKER_HOST:?Set DOCKER_HOST}
docker info --format 'Docker daemon: {{.Name}}' || exit 1
shasum -a 256 -c source-sha256.txt || exit 1
if [[ -e results-prev-20261129b ]]; then mv results-prev-20261129b "results-prev-20261129b-$(date +%Y%m%d%H%M%S)"; fi
cp -R results results-prev-20261129b || exit 1
cleanup() {
  ids=$(docker ps -aq --filter label=terminal-bench-shard2-owner=round2)
  [[ -z "$ids" ]] || docker rm -f $ids
  for n in distribution-search dna-assembly dna-insert extract-elf extract-moves-from-video feal-differential-cryptanalysis feal-linear-cryptanalysis financial-document-processor fix-code-vulnerability fix-git fix-ocaml-gc git-leak-recovery gpt2-codegolf headless-terminal hf-model-inference; do docker rmi "terminal-bench-shard2-$n" >/dev/null 2>&1 || true; done
}
trap cleanup EXIT
ALL_BASELINES=1 python3 run2.py
python3 replay-probes.py
