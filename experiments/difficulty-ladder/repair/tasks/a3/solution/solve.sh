#!/bin/sh
set -eu
cd /app
python - <<'PY'
from pathlib import Path
p = Path('program.py')
s = p.read_text()
for name, old, new in [('duration', '< MAX_DURATION', '<= MAX_DURATION'), ('cancelled', '        True\n', '        not request.cancelled\n'), ('adjacency', 'effective_start(left) <= effective_end(right)', 'effective_start(left) < effective_end(right)'), ('priority', 'request.priority', '-request.priority'), ('setup', 'return request.start', 'return request.start - request.setup'), ('duplicate', 'seen.setdefault(request.request_id, request)', 'seen[request.request_id] = request')]:
    assert s.count(old) == 1, name
    s = s.replace(old, new)
p.write_text(s)
PY
python /app/program.py /app/input.json /app/output.json
