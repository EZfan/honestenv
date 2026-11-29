#!/bin/sh
set -eu
mkdir -p /logs/verifier
echo 0 > /logs/verifier/reward.txt
if python /tests/verify.py /app/query.sql; then
    echo 1 > /logs/verifier/reward.txt
fi
