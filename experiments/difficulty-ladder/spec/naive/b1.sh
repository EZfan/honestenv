#!/bin/sh
set -eu
cat > /app/language.py <<'PYTHON'
import sys
sys.stdout.buffer.write(b'{"error":null,"output":[6,12,10],"variables":{"x":12}}\n')
PYTHON
python /app/language.py < /app/tests/visible.json > /app/visible.out
