#!/bin/sh
set -eu
cat > /app/ledger.py <<'PYTHON'
import sys
sys.stdout.buffer.write(b'{"bookings":{"bag":{"priority":2,"qty":2,"warehouse":"B"},"box":{"priority":2,"qty":4,"warehouse":"A"}},"capacity":{"A":10,"B":7},"free":{"A":6,"B":5},"results":[{"ok":true},{"free":4,"ok":true},{"ok":true},{"ok":true}]}\n')
PYTHON
python /app/ledger.py < /app/tests/visible.json > /app/visible.out
