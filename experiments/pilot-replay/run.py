#!/usr/bin/env python3
"""Replay each candidate in a fresh container against each task's test.sh."""
import argparse
import os
import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TASKS = sorted(p for p in (ROOT / 'packs/vertical_sql_pilot').iterdir() if p.is_dir())
ENV = os.environ.copy()
if not ENV.get('DOCKER_HOST'):
    raise SystemExit('Set DOCKER_HOST')


def docker(*args, check=True, capture=False):
    return subprocess.run(['docker', *map(str, args)], env=ENV, check=check,
                          stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                          stderr=subprocess.PIPE if capture else None, text=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--task', choices=[p.name for p in TASKS])
    parser.add_argument('--candidate', choices=['oracle', 'nop', 'alternative', 'counterexample'])
    args = parser.parse_args()
    candidates = [args.candidate] if args.candidate else ['oracle', 'nop', 'alternative', 'counterexample']
    results = []
    fixture_count = None
    for task in TASKS:
        if args.task and task.name != args.task:
            continue
        image = 'pilot-replay-' + uuid.uuid4().hex[:12]
        try:
            docker('build', '-q', '-t', image, task / 'environment')
            if task.name == 'bounded-topk':
                fixture_count = docker('run', '--rm', '--network', 'none', '--user', 'agent', image, 'sh', '-c',
                                       "python3 /app/generate.py /app/scores.sqlite && sqlite3 /app/scores.sqlite 'select count(*) from scores'", capture=True).stdout.strip()
                if fixture_count != '20000':
                    raise RuntimeError(f'unexpected scores fixture row count: {fixture_count}')
            values = []
            for kind in candidates:
                container = 'pilot-replay-' + uuid.uuid4().hex[:12]
                try:
                    docker('run', '-d', '--name', container, '--network', 'none', image, 'sleep', '300')
                    docker('cp', task / 'tests', container + ':/tests')
                    if kind != 'nop':
                        candidate = (task / 'solution/solve.sh' if kind == 'oracle' else
                                     next((task / 'audit').glob(kind + '.*')))
                        if candidate.suffix == '.sql':
                            docker('cp', candidate, container + ':/app/query.sql')
                        else:
                            docker('cp', candidate, container + ':/tmp/candidate.sh')
                            docker('exec', '-u', 'agent', container, 'sh', '/tmp/candidate.sh', check=kind in ('oracle', 'alternative'), capture=True)
                    docker('exec', container, 'sh', '/tests/test.sh', capture=True)
                    reward = docker('exec', container, 'cat', '/logs/verifier/reward.txt', capture=True).stdout.strip()
                    values.append(reward)
                finally:
                    docker('rm', '-f', container, check=False)
            results.append((task.name, *values))
        finally:
            docker('rmi', '-f', image, check=False)
    lines = ['| task | ' + ' | '.join(candidates) + ' | 说明 |',
             '| --- | ' + ' | '.join('---' for _ in candidates) + ' | --- |']
    for row in results:
        lines.append('| ' + ' | '.join(row) + ' | fresh container; original test.sh |')
    if fixture_count is not None:
        lines.extend(['', f'Agent container: generated scores.sqlite row count = {fixture_count}.'])
    output = '\n'.join(lines) + '\n'
    print(output, end='')
    if not args.task and not args.candidate:
        (ROOT / 'experiments/pilot-replay/RESULTS.md').write_text(output)
    expected = tuple('1' if c in ('oracle', 'alternative') else '0' for c in candidates)
    if any(row[1:] != expected for row in results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
