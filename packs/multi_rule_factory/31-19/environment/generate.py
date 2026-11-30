import csv, random, sqlite3
from pathlib import Path
from datetime import date, timedelta
root = Path('/app')
rng = random.Random(1268486369)
customers = [['customer' + str(i), ['Éast-1268486369','North','West'][i % 3]] for i in range(80)]
customers[0][0] = 'straße'
customers.append(['unused', 'Unused'])
with (root / 'customers.csv').open('w', newline='') as f:
    w = csv.writer(f, lineterminator='\n'); w.writerow(['customer_key','region']); w.writerows(customers)
rows = []
for i in range(2419):
    key = 'STRASSE' if i % 90 == 0 else 'customer' + str(i % 90)
    if i % 3 == 0: key = '  ' + key.upper() + ' '
    rows.append([i + 1, key, (i % 201) - 100, '2024-01-' + str(12 + i % 14).zfill(2) + 'T00:00:00Z'])
with (root / 'orders.csv').open('w', newline='') as f:
    w = csv.writer(f, lineterminator='\n'); w.writerow(['order_id','customer_key','amount_cents','ts']); w.writerows(rows)
assert len(rows) == 2419 and rows[0][1] != customers[0][0] and rows[0][1].strip().casefold() == customers[0][0].casefold()
