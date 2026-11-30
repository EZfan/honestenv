import csv
import json


def normalize(key):
    return key.strip().casefold()


def main():
    with open('customers.csv', encoding='utf-8', newline='') as source:
        customers = {
            normalize(row['customer_key']): row['region']
            for row in csv.DictReader(source)
        }

    totals = {}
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
            aggregate = totals.setdefault(region, [0, 0])
            aggregate[0] += 1
            aggregate[1] += int(row['amount_cents'])

    report = {
        'regions': [
            {'region': region, 'orders': totals[region][0],
             'total_cents': totals[region][1]}
            for region in sorted(totals)
        ],
        'orphans': orphans,
        'orphan_keys': sorted(orphan_keys),
    }
    with open('report.json', 'w', encoding='ascii', newline='') as output:
        json.dump(report, output, ensure_ascii=True, separators=(',', ':'))


if __name__ == '__main__':
    main()
