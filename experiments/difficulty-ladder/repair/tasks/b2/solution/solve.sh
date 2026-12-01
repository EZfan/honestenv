#!/bin/sh
set -eu
cd /app
python - <<'PY'
from pathlib import Path
p = Path('program.py')
s = p.read_text()
for name, old, new in [('performance', 'if identity in list(seen):', 'if identity in seen:'), ('duplicate', 'for event in reversed(events):\n        identity', 'for event in events:\n        identity'), ('ordering', 'return event.sequence, ""', 'return event.sequence, event.event_id'), ('status', '{"closed"}', '{"closed", "approved"}'), ('unit', '"hour": 30', '"hour": 60'), ('threshold', '> SERVICE_LIMIT', '>= SERVICE_LIMIT'), ('reset', 'self.current = self.current\n        self.resets', 'self.current = 0\n        self.resets'), ('idle', 'self.time.idle += amount\n        self.cycle.extend(amount)', 'self.time.idle += amount'), ('repair', 'REPAIR_LIMIT = 480', 'REPAIR_LIMIT = 360'), ('severity', '{"critical"}', '{"high", "critical"}')]:
    assert s.count(old) == 1, name
    s = s.replace(old, new)
p.write_text(s)
PY
python /app/program.py /app/input.json /app/output.json
