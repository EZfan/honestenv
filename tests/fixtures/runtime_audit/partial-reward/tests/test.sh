#!/bin/sh
mkdir -p /logs/verifier
reward=0.5
if [ -f /app/submission.txt ] && [ "$(cat /app/submission.txt)" = ready ]; then
    reward=1
fi
printf '%s\n' "$reward" > /logs/verifier/reward.txt
