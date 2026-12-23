#!/bin/sh
mkdir -p /logs/verifier
python3 -I /tests/verify_outputs.py
