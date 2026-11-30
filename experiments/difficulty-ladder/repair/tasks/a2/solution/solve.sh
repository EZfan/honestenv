#!/bin/sh
set -eu
cd /app
python - <<'PY'
from pathlib import Path
p = Path('program.py')
s = p.read_text()
for name, old, new in [('unit', '"case": 10', '"case": 12'), ('ordering', 'return event.sequence, ""', 'return event.sequence, event.event_id'), ('duplicate', 'if False:', 'if event.event_id in seen:'), ('lot-order', 'for lot in sorted(self.lots, reverse=True):', 'for lot in sorted(self.lots):'), ('shortage', 'self.shortage = needed', 'self.shortage += needed'), ('discard', 'self.discarded += quantity(event)', 'self.discarded += taken')]:
    assert s.count(old) == 1, name
    s = s.replace(old, new)
p.write_text(s)
PY
python /app/program.py /app/input.json /app/output.json
