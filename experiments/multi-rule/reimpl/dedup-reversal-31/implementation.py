import csv
import json
from pathlib import Path


def main():
    latest = {}
    with Path('events.csv').open(encoding='utf-8', newline='') as source:
        for row in csv.DictReader(source):
            key = row['key']
            version = int(row['version'])
            if key not in latest or version > latest[key][0]:
                latest[key] = (version, row)

    daily = {}
    for _, row in latest.values():
        if row['status'] != 'void':
            date = row['ts'].split('T', 1)[0]
            daily[date] = daily.get(date, 0) + int(row['amount_cents'])

    Path('daily.json').write_text(
        json.dumps(daily, sort_keys=True, separators=(',', ':')), encoding='utf-8'
    )


if __name__ == '__main__':
    main()
