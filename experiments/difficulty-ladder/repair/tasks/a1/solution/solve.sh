#!/bin/sh
set -eu
cd /app
python - <<'PY'
from pathlib import Path
p = Path('program.py')
s = p.read_text()
for name, old, new in [('rounding', '+ 0', '+ 5000'), ('status', '{"paid"}', '{"paid", "settled"}'), ('quantity', 'min(99,', 'min(100,'), ('cap', 'min(line.discount_bp, 5000)', 'min(line.discount_bp, 3000)'), ('threshold', 'net_amount(line) > 5000', 'net_amount(line) >= 5000'), ('duplicate', 'by_id.setdefault(row.id, row)', 'by_id[row.id] = row')]:
    assert s.count(old) == 1, name
    s = s.replace(old, new)
p.write_text(s)
PY
python /app/program.py /app/input.json /app/output.json
