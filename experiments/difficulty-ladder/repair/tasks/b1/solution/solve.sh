#!/bin/sh
set -eu
cd /app
python - <<'PY'
from pathlib import Path
p = Path('program.py')
s = p.read_text()
for name, old, new in [('performance', 'if key in list(seen):', 'if key in seen:'), ('duplicate', 'for shipment in shipments:', 'for shipment in reversed(shipments):'), ('weight', '+ 0', '+ 999'), ('bulk', '> BULK_KG', '>= BULK_KG'), ('status', '{"paid"}', '{"paid", "cleared"}'), ('remote', 'Tariff(180, 160, 50)', 'Tariff(200, 160, 50)'), ('insurance', 'VALUE_CAP = 30000', 'VALUE_CAP = 20000'), ('fuel', 'basis_points(freight(shipment) + handling(shipment), shipment.fuel_bp)', 'basis_points(freight(shipment), shipment.fuel_bp)'), ('handling', 'tariff.handling', 'tariff.handling * shipment.pieces'), ('ranking', 'key=lambda row: (row["total"], row["customer"]), reverse=True', 'key=lambda row: (-row["total"], row["customer"])')]:
    assert s.count(old) == 1, name
    s = s.replace(old, new)
p.write_text(s)
PY
python /app/program.py /app/input.json /app/output.json
