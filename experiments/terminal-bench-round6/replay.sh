#!/bin/bash
if [ ! -d "$(dirname "$0")/upstream" ]; then echo "upstream/ snapshot missing, see experiments/README.md"; exit 2; fi
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
shasum -a 256 -c source-sha256.txt
python3 run.py
python3 probe.py
python3 probe-nginx.py
python3 probe-polyglot.py
