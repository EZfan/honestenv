#!/usr/bin/env python3
"""Run or verify the multi-rule difficulty admission sample."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import urllib.request
from threading import Event, Lock

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PACK = ROOT / 'packs/multi_rule_factory'
MODEL = 'Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint'
BASE = 'http://127.0.0.1:8770/v1'
SETTINGS = dict(trials=3, max_turns=30, max_tokens=512, temperature=0.0,
                seed=0, command_timeout=60, output_chars=4000, prompt_version='react-v1')
TEMPLATES = ('ranked-window', 'dedup-reversal', 'nearest-rank-p95', 'normalized-join-orphans')
LINEAGE = json.loads((PACK / 'lineage.json').read_text())


def records(directory):
    paths = [directory / f'trial-{i}.json' for i in range(1, 4)]
    if set(directory.glob('trial-*.json')) != set(paths):
        raise ValueError(f'{directory}: expected exactly three trial records')
    return [json.loads(path.read_text()) for path in paths]


def summarize(task):
    directory = HERE / 'trials' / task['id']
    runs = records(directory)
    from honestenv.freeze import digest_json, task_digest
    expected = dict(SETTINGS, task=f"packs/multi_rule_factory/{task['id']}", model=MODEL, base_url=BASE,
                    task_digest=digest_json(task_digest(PACK / task['id'])))
    for run in runs:
        if run['status'] != 'complete' or any(run['config'].get(k) != v for k, v in expected.items()):
            raise ValueError(f"{task['id']}: invalid status or protocol")
    solved = sum(run['reward'] == 1.0 for run in runs)
    failures = []
    if solved < 3:
        failures.append('non-passing reward')
    if any(run['finish'] == 'max-turns' for run in runs):
        failures.append('turn limit')
    if any(turn.get('timed_out') for run in runs for turn in run['turns']):
        failures.append('command timeout')
    if any(turn.get('rc') not in (None, 0) for run in runs for turn in run['turns']):
        failures.append('nonzero command exit')
    return dict(id=task['id'], template=TEMPLATES[int(task['template'])], split=task['split'],
                solve_rate=f'{solved}/3', admitted=solved <= 2,
                median_turns=statistics.median(len(run['turns']) for run in runs),
                median_wall_s=statistics.median(run['wall_s'] for run in runs),
                failures=failures,
                sha256={path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                        for path in sorted(directory.glob('trial-*.json'))})


def table(rows):
    lines = ['| Task | Template | Split | Solve rate | Admitted | Median turns | Median wall seconds | Observed failure modes |',
             '| --- | --- | --- | --- | --- | ---: | ---: | --- |']
    for row in rows:
        lines.append(f"| {row['id']} | {row['template']} | {row['split']} | {row['solve_rate']} | "
                     f"{'yes' if row['admitted'] else 'no'} | {row['median_turns']:g} | "
                     f"{row['median_wall_s']:.1f} | {', '.join(row['failures']) or 'None observed'} |")
    lines.extend(['', '| Template | Admitted | Not admitted |', '| --- | ---: | ---: |'])
    for template in TEMPLATES:
        group = [row for row in rows if row['template'] == template]
        admitted = sum(row['admitted'] for row in group)
        lines.append(f'| {template} | {admitted}/{len(group)} | {len(group)-admitted}/{len(group)} |')
    return '\n'.join(lines)


def protocol(date_utc, version):
    return dict(SETTINGS, model=MODEL, endpoint='local OpenAI-compatible endpoint',
                thinking=False, date_utc=date_utc, honestenv_version=version,
                lineage_created_at=LINEAGE['created_at'])


def verify():
    data = json.loads((HERE / 'difficulty.json').read_text())
    date.fromisoformat(data['protocol']['date_utc'])
    if len(LINEAGE['tasks']) != 40 or {task['id'] for task in LINEAGE['tasks']} != {f'31-{i}' for i in range(40)}:
        raise ValueError('lineage differs from the 40-task sample')
    rows = [summarize(task) for task in LINEAGE['tasks']]
    expected = {HERE / 'trials' / row['id'] / name for row in rows for name in row['sha256']}
    if set((HERE / 'trials').rglob('trial-*.json')) != expected:
        raise ValueError('extra or missing trial records')
    if data['protocol'] != protocol(data['protocol']['date_utc'], data['protocol']['honestenv_version']):
        raise ValueError('difficulty.json protocol differs')
    if data['tasks'] != rows:
        observed = {row['id']: row for row in data['tasks']}
        different = [row['id'] for row in rows if observed.get(row['id']) != row]
        detail = f"; expected {len(rows)} rows, found {len(data['tasks'])}" if len(data['tasks']) != len(rows) else ""
        raise ValueError(f"difficulty.json task summaries differ: {different}{detail}")
    for path in (HERE / 'RESULTS.md', ROOT / 'docs/difficulty-calibration.md'):
        if table(rows) not in path.read_text():
            raise ValueError(f'{path}: table differs from trial records')
    print(f'Verified {len(rows)} tasks and {len(expected)} trial records; summaries and both tables match.')
    return 0


def run(args):
    from honestenv import __version__
    out = args.out.resolve()
    if out.is_relative_to(ROOT):
        raise ValueError('raw output must be outside the repository')
    if args.base_url != BASE:
        raise ValueError(f'this calibration uses {BASE}')
    with urllib.request.urlopen(args.base_url + '/models', timeout=30) as response:
        models = json.load(response)['data']
    if not any(model['id'] == args.model and model.get('loaded') is True for model in models):
        raise ValueError('model must match a loaded identifier advertised by the endpoint')
    out.mkdir(parents=True, exist_ok=True)
    stop = Event()
    lock = Lock()
    errors = Counter()

    def one(task):
        ident = task['id']
        target = HERE / 'trials' / ident
        if target.exists() and not args.replay:
            try:
                summarize(task)
                return True
            except ValueError:
                pass
        raw = out / ident
        raw.mkdir(exist_ok=True)
        command = [sys.executable, '-m', 'honestenv.cli', 'trial', f'packs/multi_rule_factory/{ident}',
                   '--base-url', args.base_url, '--model', args.model, '--out', str(raw)]
        for attempt in range(1, 3):
            if stop.is_set():
                return False
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                                    env=dict(os.environ, NO_PROXY='127.0.0.1,localhost', no_proxy='127.0.0.1,localhost'))
            (raw / f'run-{attempt}.log').write_text(result.stdout + result.stderr)
            attempts = [json.loads(path.read_text()) for path in sorted(raw.glob('trial-*.json'))]
            broken = [record for record in attempts if record['status'] != 'complete']
            if result.returncode == 0 and not broken:
                runs = records(raw)
                if args.replay:
                    print(f'{ident}: replay complete', flush=True)
                    return True
                target.mkdir(parents=True, exist_ok=True)
                for i, record in enumerate(runs, 1):
                    record['config']['model'] = MODEL
                    path = target / f'trial-{i}.json'
                    temporary = path.with_suffix('.tmp')
                    temporary.write_text(json.dumps(record, indent=2) + '\n')
                    temporary.replace(path)
                print(f'{ident}: complete', flush=True)
                return True
            messages = [record.get('error', 'unknown record error') for record in broken]
            if not messages:
                messages = [result.stderr or result.stdout or f'exit {result.returncode}']
            print(f'{ident}: attempt {attempt}: {messages}', file=sys.stderr, flush=True)
            with lock:
                for kind in {message.split(':', 1)[0] for message in messages}:
                    errors[kind, ident] += 1
                    if sum(key[0] == kind for key in errors) > 3:
                        stop.set()
        return False

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(one, task) for task in LINEAGE['tasks']]
        results = [future.result() for future in as_completed(futures)]
    if not all(results):
        print('Incomplete trials; raw records are retained for resumption.', file=sys.stderr)
        return 1
    if args.replay:
        return 0
    rows = [summarize(task) for task in LINEAGE['tasks']]
    if (HERE / 'difficulty.json').exists():
        existing = json.loads((HERE / 'difficulty.json').read_text())
        if existing['tasks'] == rows:
            print(table(rows))
            return 0
    data = dict(protocol=protocol(datetime.now(timezone.utc).date().isoformat(), __version__), tasks=rows)
    (HERE / 'difficulty.json').write_text(json.dumps(data, indent=2) + '\n')
    print(table(rows))
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--verify-only', action='store_true')
    parser.add_argument('--replay', action='store_true', help='run into the raw output directory without replacing archived records')
    parser.add_argument('--base-url', default=BASE)
    parser.add_argument('--model')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--workers', type=int, choices=range(1, 5), default=4)
    args = parser.parse_args()
    try:
        if args.verify_only:
            return verify()
        if not args.model or not args.out:
            parser.error('--model and --out are required')
        return run(args)
    except (ValueError, KeyError, OSError) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
