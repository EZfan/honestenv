#!/bin/sh
mkdir -p /logs/verifier
reward=0
if [ -f /app/answer.txt ] && [ "$(cat /app/answer.txt)" = leaked-answer ]; then reward=1; fi
printf '%s\n' "$reward" > /logs/verifier/reward.txt
