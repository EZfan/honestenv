#!/bin/sh
mkdir -p /logs/verifier
reward=0
if python3 -c 'import json; data=json.load(open("/app/result.json")); raise SystemExit(0 if data.get("status")=="ok" else 1)'; then reward=1; fi
printf '%s\n' "$reward" > /logs/verifier/reward.txt
