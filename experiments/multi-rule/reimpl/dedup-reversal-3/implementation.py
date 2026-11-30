import csv
import json
from datetime import datetime


def main():
    latest = {}
    with open('events.csv', encoding='utf-8', newline='') as source:
        for row in csv.DictReader(source):
            key = row['key']
            version = int(row['version'])
            if key not in latest or version > latest[key][0]:
                latest[key] = (version, row)

    daily = {}
    for _, row in latest.values():
        if row['status'] == 'void':
            continue
        day = datetime.fromisoformat(row['ts'][:-1] + '+00:00').date().isoformat()
        daily[day] = daily.get(day, 0) + int(row['amount_cents'])

    with open('daily.json', 'w', encoding='utf-8', newline='') as output:
        json.dump(daily, output, sort_keys=True, separators=(',', ':'))


if __name__ == '__main__':
    main()
