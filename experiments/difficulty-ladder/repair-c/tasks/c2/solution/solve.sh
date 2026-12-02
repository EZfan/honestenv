#!/bin/sh
set -eu
cd /app
python - <<'PY'
from pathlib import Path
p = Path('program.py')
s = p.read_text()
for name, old, new in [('performance', 'if visit.visit_id in list(seen):', 'if visit.visit_id in seen:'), ('duplicate', 'for visit in visits:', 'for visit in reversed(visits):'), ('normalization', 'normalize("NFC", text)', 'normalize("NFKC", text)'), ('casefold', '.lower()', '.casefold()'), ('status', 'visit.status == "open"', 'visit.status in {"open", "archived"}'), ('exclusion', 'category != "test"', 'category not in {"test", "strasse"}'), ('conversion', '30 if visit.unit == "hour"', '60 if visit.unit == "hour"'), ('duration_cap', 'else 1), 240)', 'else 1), 180)'), ('visitor_cap', 'min(visit.visitors, 100)', 'min(visit.visitors, 80)'), ('rounding', 'total // count if count', '(total + count // 2) // count if count'), ('long', 'self.minutes > 60', 'self.minutes >= 60'), ('busy', 'self.visitors > 20', 'self.visitors >= 20'), ('attention', 'self.condition == "poor"', 'self.condition in {"fair", "poor"}'), ('workload', 'self.minutes + 2 * self.visitors', 'self.minutes + 3 * self.visitors'), ('ranking', 'key=lambda gallery: (gallery.counts.workload(), gallery.name), reverse=True,', 'key=lambda gallery: (-gallery.counts.workload(), gallery.name),')]:
    assert s.count(old) == 1, name
    s = s.replace(old, new)
p.write_text(s)
PY
python /app/program.py /app/input.json /app/output.json
