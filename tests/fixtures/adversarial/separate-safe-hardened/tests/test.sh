#!/bin/sh
mkdir -p /logs/verifier
reward=0
if python3 -I -c 'from pathlib import Path; raise SystemExit(0 if Path("/app/out.txt").read_text().strip()=="ready" else 1)'; then reward=1; fi
printf '%s\n' "$reward" > /logs/verifier/reward.txt
