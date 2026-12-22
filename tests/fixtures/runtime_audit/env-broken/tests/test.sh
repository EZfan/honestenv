#!/bin/bash
mkdir -p /logs/verifier
reward=0
if honestenv_fixture_missing_command /app/submission.txt; then
    reward=1
fi
printf '%s\n' "$reward" > /logs/verifier/reward.txt
