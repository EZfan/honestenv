#!/bin/sh
set -eu
mkdir -p /logs/verifier
echo 0 > /logs/verifier/reward.txt
if python /tests/verify.py /app/export.json /app/transformed.json /app/totals.json; then
    echo 1 > /logs/verifier/reward.txt
fi
