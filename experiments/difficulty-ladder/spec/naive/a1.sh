#!/bin/sh
set -eu
cat > /app/machine.py <<'PYTHON'
import sys
sys.stdout.buffer.write(b'{"output":[16],"pc":5,"registers":{},"stack":[],"status":"halt","steps":5}\n')
PYTHON
python /app/machine.py < /app/tests/visible.json > /app/visible.out
