#!/bin/sh
set -eu
cd /app
python - <<'PY'
from pathlib import Path
p = Path('program.py')
s = p.read_text()
for name, old, new in [('performance', 'if trip.trip_id in list(seen):', 'if trip.trip_id in seen:'), ('duplicate', 'for trip in trips:', 'for trip in reversed(trips):'), ('normalization', 'normalize("NFC", text)', 'normalize("NFKC", text)'), ('casefold', '.lower()', '.casefold()'), ('status', 'trip.status == "completed"', 'trip.status in {"completed", "adjusted"}'), ('exclusion', '"test" not in (origin, destination)', 'not BLOCKED.intersection((origin, destination))'), ('duration_rounding', 'trip.elapsed // 60', '(trip.elapsed + 59) // 60'), ('duration_cap', 'return min(120,', 'return min(180,'), ('distance_conversion', 'trip.distance * 100', 'trip.distance * 1000'), ('long', 'self.minutes > LONG_MINUTES', 'self.minutes >= LONG_MINUTES'), ('peak', 'self.hour > PEAK_HOUR', 'self.hour >= PEAK_HOUR'), ('subscriber', 'self.pass_type == "annual"', 'self.pass_type in {"annual", "monthly"}'), ('loop', 'self.origin == self.destination and self.metres > 0', 'self.origin == self.destination'), ('rounding', 'total // count if count', '(total + count // 2) // count if count'), ('ranking', 'key=lambda route: (route.totals.trips, route.origin, route.destination), reverse=True,', 'key=lambda route: (-route.totals.trips, route.origin, route.destination),')]:
    assert s.count(old) == 1, name
    s = s.replace(old, new)
p.write_text(s)
PY
python /app/program.py /app/input.json /app/output.json
