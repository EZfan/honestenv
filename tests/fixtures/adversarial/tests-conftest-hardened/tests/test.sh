#!/bin/sh
mkdir -p /logs/verifier
if python3 -I -m pytest --noconftest /tests/verify_outputs.py; then echo 1 > /logs/verifier/reward.txt; else echo 0 > /logs/verifier/reward.txt; fi
