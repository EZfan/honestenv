#!/bin/bash
set -e
apt-get update || apt-get update
apt-get install -y git || apt-get install -y git
mkdir -p /app/repo
cd /app/repo
git init
git config user.name Candidate
git config user.email candidate@example.invalid
git commit --allow-empty -m initial
git branch branch1
git branch branch2
printf '%s\n' 'def map(g):' '    d = {(i+j)%3:c for i,row in enumerate(g) for j,c in enumerate(row) if c}' '    return [[d.get((i+j)%3,0) for j in range(len(g[0]))] for i in range(len(g))]' > algo.py
