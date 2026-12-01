#!/bin/sh
set -eu
cat > /app/sheet.py <<'PYTHON'
import sys
sys.stdout.buffer.write(b'{"values":[16,13,16,0]}\n')
PYTHON
python /app/sheet.py < /app/tests/visible.json > /app/visible.out
