import json
from collections import defaultdict


def main():
    latencies = defaultdict(list)
    with open('latency.log', encoding='utf-8') as source:
        for line in source:
            fields = dict(field.split('=', 1) for field in line.split())
            if fields['status'] != 'client_error':
                latencies[fields['service']].append(int(fields['ms']))

    result = {}
    for service, values in latencies.items():
        n = len(values)
        if n >= 22:
            values.sort()
            rank = (95 * n + 99) // 100
            result[service] = values[rank - 1]

    with open('p95.json', 'w', encoding='utf-8') as output:
        json.dump(result, output, sort_keys=True, ensure_ascii=True, separators=(',', ':'))


if __name__ == '__main__':
    main()
