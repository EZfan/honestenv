import csv
import json
from pathlib import Path


def normalize(key):
    return key.strip().casefold()


def main():
    with open('customers.csv', encoding='utf-8', newline='') as source:
        customers = {
            normalize(row['customer_key']): row['region']
            for row in csv.DictReader(source)
        }

    regions = {}
    orphans = 0
    orphan_keys = set()
    with open('orders.csv', encoding='utf-8', newline='') as source:
        for row in csv.DictReader(source):
            key = normalize(row['customer_key'])
            if key not in customers:
                orphans += 1
                orphan_keys.add(key)
                continue
            region = customers[key]
            aggregate = regions.setdefault(region, {
                'region': region, 'orders': 0, 'total_cents': 0
            })
            aggregate['orders'] += 1
            aggregate['total_cents'] += int(row['amount_cents'])

    report = {
        'regions': [regions[region] for region in sorted(regions)],
        'orphans': orphans,
        'orphan_keys': sorted(orphan_keys),
    }
    Path('report.json').write_text(
        json.dumps(report, ensure_ascii=True, separators=(',', ':')),
        encoding='ascii',
    )


if __name__ == '__main__':
    main()
