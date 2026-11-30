#!/bin/sh
set -eu
mkdir -p /logs/verifier
chmod 700 /logs/verifier /tests
echo 0 > /logs/verifier/reward.txt
if python -I /tests/verify.py /app/language.py /app/visible.out; then
    echo 1 > /logs/verifier/reward.txt
fi
