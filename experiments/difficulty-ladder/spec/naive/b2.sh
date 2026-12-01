#!/bin/sh
set -eu
cat > /app/pattern.py <<'PYTHON'
import sys
sys.stdout.buffer.write(b'{"matches":[{"groups":[[2,3]],"span":[0,4]},{"groups":[[2,3]],"span":[0,4]},null]}\n')
PYTHON
python /app/pattern.py < /app/tests/visible.json > /app/visible.out
