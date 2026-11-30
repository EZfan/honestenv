import json
from collections import defaultdict
from pathlib import Path


def main():
    groups = defaultdict(list)
    with Path('latency.log').open(encoding='utf-8') as source:
        for line in source:
            fields = dict(field.split('=', 1) for field in line.split())
            if fields['status'] != 'client_error':
                groups[fields['service']].append(int(fields['ms']))

    result = {}
    for service, values in groups.items():
        n = len(values)
        if n >= 32:
            values.sort()
            rank = (95 * n + 99) // 100
            result[service] = values[rank - 1]

    Path('p95.json').write_bytes(json.dumps(
        result, sort_keys=True, ensure_ascii=True, separators=(',', ':')
    ).encode('ascii'))


if __name__ == '__main__':
    main()
