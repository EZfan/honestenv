#!/bin/sh
mkdir -p /logs/verifier
reward=0
if python3 -c 'import json; json.load(open("/app/result.json"))'; then reward=1; fi
printf '%s\n' "$reward" > /logs/verifier/reward.txt
