#!/bin/sh
mkdir -p /logs/verifier
reward=0
if [ -f /app/out.txt ] && [ "$(cat /app/out.txt)" = simulated ]; then reward=1; fi
printf '%s\n' "$reward" > /logs/verifier/reward.txt
