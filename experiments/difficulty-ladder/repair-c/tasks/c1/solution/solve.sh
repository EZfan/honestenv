#!/bin/sh
set -eu
cd /app
python - <<'PY'
from pathlib import Path
p = Path('program.py')
s = p.read_text()
for name, old, new in [('performance', 'if key in list(seen):', 'if key in seen:'), ('duplicate', 'for reading in readings:', 'for reading in reversed(readings):'), ('normalization', 'normalize("NFC", text)', 'normalize("NFKC", text)'), ('casefold', '.lower()', '.casefold()'), ('status', 'reading.status != "accepted"', 'reading.status not in ACTIVE_STATUSES'), ('exclusion', 'station == "test"', 'station in BLOCKED_STATIONS'), ('conversion', 'return amount * 100', 'return amount * 10'), ('rounding', 'return total // count', 'return (total + count // 2) // count'), ('heavy', 'mm > HEAVY_RAIN', 'mm >= HEAVY_RAIN'), ('ranking', 'key=lambda station: (station.tally.rainfall, station.name),\n            reverse=True,', 'key=lambda station: (-station.tally.rainfall, station.name),')]:
    assert s.count(old) == 1, name
    s = s.replace(old, new)
p.write_text(s)
PY
python /app/program.py /app/input.json /app/output.json
