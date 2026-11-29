import csv, random
from pathlib import Path
rng = random.Random(1095957594)
root = Path('/app')
with (root / 'prices.csv').open('w', newline='') as f:
    w = csv.writer(f); w.writerow(['id', 'category', 'price_cents'])
    for i in range(40): w.writerow([i, ['Alpha, Inc', 'Beta', 'Gamma, Ltd'][i % 3], rng.randrange(1, 5000)])
with (root / 'records.csv').open('w', newline='') as f:
    w = csv.writer(f); w.writerow(['id', 'quantity', 'note'])
    for i in range(5949): w.writerow([rng.randrange(40), rng.randrange(1, 11), 'note, quoted'])
with (root / 'daily.csv').open('w', newline='') as f:
    w = csv.writer(f); w.writerow(['date', 'region', 'value'])
    for day in range(1, 11 + 5949 % 19):
        for region in ['East, Central', 'North', 'South']:
            if rng.randrange(4): w.writerow([f'2024-01-{day:02d}', region, rng.randrange(1000)])
