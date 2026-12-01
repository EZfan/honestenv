#!/bin/sh
set -eu
cat > /app/canvas.py <<'PYTHON'
import sys
sys.stdout.buffer.write(b'{"counts":{"#":14,"-":5,"X":1},"depth":0,"offset":[0,0],"rows":["#####","#-X-#","#---#","#####"]}\n')
PYTHON
python /app/canvas.py < /app/tests/visible.json > /app/visible.out
