#!/usr/bin/env python3
"""Run or verify the recorded calibration sample from the repository root."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time
import tomllib

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
MODEL = 'Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint'
BASE = 'http://127.0.0.1:8770/v1'
TASKS = [('tasks/bind-config', 3), ('tasks/cut-field', 3), ('tasks/date-shift', 3), ('tasks/invoice-cents', 3), ('tasks/job-order', 3), ('tasks/quoted-csv', 3), ('tasks/record-sort', 3), ('tasks/reservation-window', 3), ('tasks/text-normalize', 3), ('tasks/version-compare', 3)]
TASKS += [(f'packs/{pack}/{item}', 2 if pack == 'text_log_factory' else 3) for pack, item in [
    ('vertical_sql_factory', '17-0'), ('vertical_sql_factory', '17-2'),
    ('text_log_factory', '23-0'), ('text_log_factory', '23-3'),
    ('csv_transform_factory', '29-0'), ('csv_transform_factory', '29-1')]]


def row(name, records):
    solved = sum(r['reward'] == 1.0 for r in records)
    failures = []
    if solved < len(records):
        failures.append('non-passing reward')
    if any(r['finish'] == 'max-turns' for r in records):
        failures.append('turn limit')
    if any(t.get('timed_out') for r in records for t in r['turns']):
        failures.append('command timeout')
    if any(t.get('rc') not in (None, 0) for r in records for t in r['turns']):
        failures.append('nonzero command exit')
    return f"| {name} | {solved}/{len(records)} | {statistics.median(len(r['turns']) for r in records):g} | {statistics.median(r['wall_s'] for r in records):.1f} | {', '.join(failures) or 'None observed'} |"


def verify():
    errors = []
    doc = (ROOT / 'docs/difficulty-calibration.md').read_text()
    for setting in (MODEL, BASE, 'temperature is 0.0', 'limit is 30'):
        if setting not in doc:
            errors.append(f'document setting missing: {setting}')
    manifest = json.loads((HERE / 'manifest.json').read_text())
    if manifest['requested'] != [{'task': task, 'trials': count} for task, count in TASKS]:
        errors.append('manifest does not match the requested sample')
    requested = dict(TASKS)
    names = [item['task'] for item in manifest['completed']]
    if len(names) != len(set(names)) or any(item['task'] not in requested or item['trials'] < 1 or item['trials'] > requested[item['task']] or item['directory'] != item['task'].replace('/', '__') for item in manifest['completed']):
        errors.append('manifest contains invalid completed trials')
    paths = list((HERE / 'results').glob('*/trial-*.json'))
    expected = {HERE / 'results' / item['directory'] / f'trial-{i}.json' for item in manifest['completed'] for i in range(1, item['trials'] + 1)}
    if set(paths) != expected:
        errors.append(f'record files: found {len(paths)}, expected {len(expected)}')
    all_records = []
    reliable = 0
    for item in manifest['completed']:
        records = []
        for i in range(1, item['trials'] + 1):
            path = HERE / 'results' / item['directory'] / f'trial-{i}.json'
            if not path.exists():
                continue
            record = json.loads(path.read_text())
            records.append(record)
            all_records.append(record)
            config = record['config']
            if record['status'] != 'complete' or any(config.get(k) != v for k, v in {'model': MODEL, 'base_url': BASE, 'max_turns': 30, 'max_tokens': 512, 'temperature': 0.0, 'seed': 0, 'command_timeout': 60, 'output_chars': 4000}.items()):
                errors.append(f'invalid status or config: {path}')
        if len(records) == item['trials'] and row(item['task'], records) not in doc:
            errors.append(f'document table differs: {item["task"]}')
        if len(records) == item['trials']:
            label = tomllib.loads((ROOT / item['task'] / 'task.toml').read_text()).get('metadata', {}).get('difficulty', 'not set')
            solved = sum(r['reward'] == 1.0 for r in records)
            reliable += item['task'].startswith('tasks/') and len(records) == 3 and solved == 3
            if f"| {item['task']} | {label} | {solved}/{len(records)} |" not in doc:
                errors.append(f'document label table differs: {item["task"]}')
    builtins = sum(task.startswith('tasks/') for task, _ in TASKS)
    for statement in (f'{len(paths)}/{sum(count for _, count in TASKS)} new trials were completed', f'({reliable}/{builtins})', f'{sum(r["wall_s"] for r in all_records) / 3600:.2f} hours', 'Thinking is disabled'):
        if statement not in doc:
            errors.append(f'document summary missing: {statement}')
    pilot_count = 0
    for folder in sorted((ROOT / 'experiments/pilot-model-trials/results').iterdir()):
        records = [json.loads(p.read_text()) for p in sorted(folder.glob('trial-*.json'))]
        pilot_count += len(records)
        if len(records) != 3 or any(r['status'] != 'complete' or not r['config']['model'].endswith('/Qwen3.8-27B-8bit') or r['config']['base_url'] != BASE or r['config']['max_turns'] != 30 or r['config']['temperature'] != 0.0 for r in records) or row(f'packs/vertical_sql_pilot/{folder.name}', records) not in doc:
            errors.append(f'experiments/pilot-model-trials/results/{folder.name} table differs')
        else:
            label = tomllib.loads((ROOT / 'packs/vertical_sql_pilot' / folder.name / 'task.toml').read_text()).get('metadata', {}).get('difficulty', 'not set')
            if f'| packs/vertical_sql_pilot/{folder.name} | {label} | {sum(r["reward"] == 1.0 for r in records)}/3 |' not in doc:
                errors.append(f'experiments/pilot-model-trials/results/{folder.name} label table differs')
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        return 1
    print(f'Verified {len(paths)} baseline records and {pilot_count} experiments/pilot-model-trials/ records; tables and settings match.')
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify-only', action='store_true')
    parser.add_argument('--base-url', default=BASE)
    parser.add_argument('--model')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--budget-seconds', type=int, default=4 * 3600)
    args = parser.parse_args()
    if args.verify_only:
        return verify()
    if not args.model or not args.out:
        parser.error('--model and --out are required for a run')
    start = time.monotonic()
    for task, count in TASKS:
        if time.monotonic() - start >= args.budget_seconds:
            print('Four-hour budget reached; remaining tasks were not started.')
            break
        output = args.out.resolve() / task.replace('/', '__')
        for index in range(1, count + 1):
            if time.monotonic() - start >= args.budget_seconds:
                print('Four-hour budget reached; remaining trials were not started.')
                return 0
            command = [sys.executable, '-m', 'honestenv.cli', 'trial', task, '--base-url', args.base_url,
                       '--model', args.model, '--trials', str(index), '--out', str(output)]
            print(f'Running {task} trial {index}', flush=True)
            result = subprocess.run(command, cwd=ROOT)
            if result.returncode:
                print(f'{task}: trial command exited {result.returncode}', file=sys.stderr)
                return result.returncode
    return 0


if __name__ == '__main__':
    sys.exit(main())
