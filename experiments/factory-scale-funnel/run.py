"""Run factory-scale funnels, or verify the committed packs without Docker."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from honestenv import factory
from honestenv.runner import DockerRunner

SOURCES = {'text-log-v1': ('text_log_factory', 23), 'csv-transform-v1': ('csv_transform_factory', 29)}
IMAGE = 'python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b'


def verify():
    count = 0
    with tempfile.TemporaryDirectory(prefix='factory-scale-funnel-verify-') as tmp:
        for source, (dirname, _) in SOURCES.items():
            pack = ROOT / 'packs' / dirname
            manifest = json.loads((pack / 'lineage.json').read_text())
            result = factory.lineage_check(pack)
            if not result['ok'] or manifest['generator'] != source:
                raise ValueError(f'{source}: invalid lineage: {result}')
            specs = {s['id']: s for s in factory.generate(manifest['seed'], manifest['count_requested'], source)}
            task_ids = {t['id'] for t in manifest['tasks']}
            actual_ids = {p.name for p in pack.iterdir() if p.is_dir()}
            if task_ids != actual_ids:
                raise ValueError(f'{source}: task directories do not match lineage')
            for task in manifest['tasks']:
                spec = specs[task['id']]
                if (spec['family_id'] != task['family_id'] or spec['structure'] != task['structure']
                        or factory._hash(spec['parameters']) != task['parameters_sha256']):
                    raise ValueError(f'{source}: specification differs for {task["id"]}')
                generated = factory.materialize(spec, Path(tmp) / source / task['id'])
                original = pack / task['id']
                originals = {p.relative_to(original) for p in original.rglob('*') if p.is_file()}
                regenerated = {p.relative_to(generated) for p in generated.rglob('*') if p.is_file()}
                if originals != regenerated or any((original / p).read_bytes() != (generated / p).read_bytes() for p in originals):
                    raise ValueError(f'{source}: task differs for {task["id"]}')
            count += len(task_ids)
            print(f'{source}: lineage OK; {len(task_ids)} tasks byte-identical')
    sql = json.loads((ROOT / 'packs/vertical_sql_factory/lineage.json').read_text())
    count += len(sql['tasks'])
    if count < 100:
        raise ValueError(f'only {count} tasks across three packs')
    print(f'three packs: {count} tasks')


def install_retry():
    original = DockerRunner.build
    def build(self, context, tag, timeout):
        failures = []
        for attempt in range(3):
            try:
                result = original(self, context, tag, timeout)
                if result.returncode == 0:
                    return result
                failures.append(result.stderr.strip() or f'exit {result.returncode}')
            except (OSError, subprocess.TimeoutExpired) as exc:
                failures.append(f'{type(exc).__name__}: {exc}')
            if attempt < 2:
                time.sleep(30)
        first_lines = [next((line for line in error.splitlines() if line.strip()), '(empty)') for error in failures]
        detail = '\n'.join(f'attempt {i}: {failure}' for i, failure in enumerate(failures, 1))
        return subprocess.CompletedProcess(['docker', 'build'], 1, '', f'three build failures: {first_lines}\n{detail}')
    DockerRunner.build = build


def run(source, seed, count, workdir):
    if not os.environ.get('DOCKER_HOST'):
        raise ValueError('DOCKER_HOST must be set to the Docker daemon socket')
    subprocess.run(['docker', 'pull', IMAGE], check=True)
    install_retry()
    revision = hashlib.sha256(Path(factory.__file__).read_bytes()).hexdigest()[:16]
    work = Path(workdir) / source / revision
    state = factory.funnel(seed, count, work / 'tasks', work / 'checkpoint.json', source=source)
    accepted = [i for i in state['items'] if not i['reason'] and i['stages'].get('split', {}).get('passed')]
    summary = {'source': source, 'seed': seed, 'count': count, 'stages': state['stages'],
               'rewards': {case: dict(Counter(str(r) for i in state['items'] if 'docker' in i['stages'] for r in i['stages']['docker']['data'].get(case, {}).get('rewards', []))) for case in ('oracle', 'nop', 'tamper-fixture')},
               'review_cases': {i['spec']['id']: i['stages']['docker']['data'].get('tamper-fixture', {}).get('rewards', []) for i in state['items'] if i['spec']['id'] in ('23-0', '23-3', '29-0', '29-1') and 'docker' in i['stages']},
               'excluded': dict(Counter(i['reason'] for i in state['items'] if i['reason']))}
    (ROOT / 'experiments/factory-scale-funnel' / f'{source}-summary.json').write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print(json.dumps(summary, indent=2), flush=True)
    if len(accepted) < 34:
        raise RuntimeError(f'{source}: only {len(accepted)} passed; inspect {work / "checkpoint.json"}')
    pack = ROOT / 'packs' / SOURCES[source][0]
    with tempfile.TemporaryDirectory(prefix='factory-scale-funnel-pack-', dir=pack.parent) as temp:
        staged = Path(temp) / 'pack'
        staged.mkdir()
        for item in accepted:
            shutil.copytree(work / 'tasks' / item['spec']['id'], staged / item['spec']['id'])
        factory.write_lineage(state, staged)
        (staged / 'README.md').write_text(f'# {source} factory pack\n\nGenerated by `python experiments/factory-scale-funnel/run.py --source {source} --seed {seed} --count {count}`. See `docs/factory-scale-quality-card.md`.\n')
        staged_check = factory.lineage_check(staged)
        if not staged_check['ok']:
            raise RuntimeError(f'lineage check failed: {staged_check}')
        backup = Path(temp) / 'previous'
        if pack.exists():
            pack.rename(backup)
        try:
            staged.rename(pack)
        except OSError:
            if backup.exists():
                backup.rename(pack)
            raise
    check = factory.lineage_check(pack)
    if not check['ok']:
        raise RuntimeError(f'lineage check failed: {check}')
    print(f'{source}: wrote {len(accepted)} tasks; lineage OK')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', choices=SOURCES)
    parser.add_argument('--seed', type=int)
    parser.add_argument('--count', type=int, default=40)
    parser.add_argument('--verify-only', action='store_true')
    parser.add_argument('--workdir', default='/tmp/factory-scale-funnel')
    args = parser.parse_args()
    if args.verify_only:
        verify()
    else:
        if not args.source:
            parser.error('--source is required unless --verify-only')
        run(args.source, args.seed if args.seed is not None else SOURCES[args.source][1], args.count, args.workdir)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        sys.exit(1)
