"""Run or verify the multi-rule factory pack."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from honestenv import factory

SOURCE = 'multi-rule-v1'
PACK = ROOT / 'packs/multi_rule_factory'
IMAGE = 'python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b'


def verify():
    manifest = json.loads((PACK / 'lineage.json').read_text())
    result = factory.lineage_check(PACK)
    if not result['ok'] or manifest['generator'] != SOURCE:
        raise ValueError(f'invalid lineage: {result}')
    tasks = manifest['tasks']
    if len(tasks) != manifest['count_requested']:
        raise ValueError(f'only {len(tasks)} tasks')
    specs = {s['id']: s for s in factory.generate(manifest['seed'], manifest['count_requested'], SOURCE)}
    if {p.name for p in PACK.iterdir() if p.is_dir()} != {t['id'] for t in tasks}:
        raise ValueError('task directories do not match lineage')
    expected_outputs = set()
    with tempfile.TemporaryDirectory(prefix='multi-rule-verify-') as tmp:
        for task in tasks:
            spec = specs[task['id']]
            if (spec['family_id'] != task['family_id'] or spec['structure'] != task['structure']
                    or factory._hash(spec['parameters']) != task['parameters_sha256']):
                raise ValueError(f'specification differs for {task["id"]}')
            generated = factory.materialize(spec, Path(tmp) / task['id'])
            original = PACK / task['id']
            original_files = {p.relative_to(original) for p in original.rglob('*') if p.is_file()}
            generated_files = {p.relative_to(generated) for p in generated.rglob('*') if p.is_file()}
            if original_files != generated_files or any((original / p).read_bytes() != (generated / p).read_bytes() for p in original_files):
                raise ValueError(f'task differs for {task["id"]}')
            decisive = json.loads((Path(tmp) / '.decisive' / (task['id'] + '.json')).read_text())
            if not all(decisive.values()):
                raise ValueError(f'rule not decisive for {task["id"]}')
            digest = json.loads((Path(tmp) / '.rule-evidence' / (task['id'] + '.json')).read_text())['expected_sha256']
            if digest in expected_outputs:
                raise ValueError(f'duplicate expected output for {task["id"]}')
            expected_outputs.add(digest)
    print(f'{SOURCE}: lineage OK; {len(tasks)} tasks byte-identical')


def run(seed, count, workdir):
    if not os.environ.get('DOCKER_HOST'):
        raise ValueError('set DOCKER_HOST to a Docker daemon socket')
    for attempt in range(3):
        result = subprocess.run(['docker', 'pull', IMAGE], capture_output=True, text=True)
        if result.returncode == 0:
            break
        if not any(x in result.stderr for x in ('failed to resolve reference', 'manifest verification failed')) or attempt == 2:
            raise RuntimeError(f'docker pull failed: {result.stderr}')
    from honestenv.runner import DockerRunner
    original_build = DockerRunner.build
    def build(self, context, tag, timeout):
        for attempt in range(3):
            result = original_build(self, context, tag, timeout)
            if result.returncode == 0:
                audit = subprocess.run(['docker', 'run', '--rm', '--network', 'none', tag, 'sh', '-c',
                                        'find / -name generate.py -not -path "/proc/*" && '
                                        r'find /app -type f \( -name top.csv -o -name daily.json -o -name p95.json -o -name report.json \)'],
                                       capture_output=True, text=True, timeout=timeout)
                if audit.returncode or audit.stdout.strip():
                    raise RuntimeError(f'image contains unexpected files: {audit.stdout} {audit.stderr}')
                return result
            if (attempt == 2 or not any(
                    x in result.stderr for x in ('failed to resolve reference', 'manifest verification failed'))):
                return result
        return result
    DockerRunner.build = build
    work = Path(workdir)
    state = factory.funnel(seed, count, work, work / 'checkpoint.json', source=SOURCE)
    accepted = [item for item in state['items'] if not item['reason'] and item['stages'].get('split', {}).get('passed')]
    cases = ('oracle', 'nop', 'tamper-fixture', 'naive-baseline')
    summary = {'source': SOURCE, 'seed': seed, 'count': count, 'stages': state['stages'],
               'decisiveness': {item['spec']['id']: {'template': item['spec']['structure'].split('-', 1)[0],
                   'rules': item['stages'].get('static', {}).get('data', {})} for item in state['items']},
               'unique_expected_outputs': {},
               'rewards': {case: dict(Counter(str(r) for item in state['items'] if 'docker' in item['stages']
                                               for r in item['stages']['docker']['data'].get(case, {}).get('rewards', []))) for case in cases},
               'excluded': dict(Counter(item['reason'] for item in state['items'] if item['reason']))}
    outputs = {}
    for item in accepted:
        spec = item['spec']
        template = spec['structure'].split('-', 1)[0]
        split = item['stages']['split']['data']['split']
        digest = json.loads((work / '.rule-evidence' / (spec['id'] + '.json')).read_text())['expected_sha256']
        outputs.setdefault(template, {}).setdefault(split, set()).add(digest)
    summary['unique_expected_outputs'] = {template: {split: len(values) for split, values in splits.items()}
                                         for template, splits in outputs.items()}
    (ROOT / 'experiments/multi-rule/summary.json').write_text(json.dumps(summary, indent=2, sort_keys=True) + '\n')
    print(json.dumps(summary, indent=2), flush=True)
    if len(accepted) < 34:
        raise RuntimeError(f'only {len(accepted)} passed; see {work / "checkpoint.json"}')
    if len(accepted) != count:
        raise RuntimeError(f'{count - len(accepted)} candidates failed; all four gates must pass for every candidate')
    PACK.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='multi-rule-pack-', dir=PACK.parent) as tmp:
        staged = Path(tmp) / 'pack'
        staged.mkdir()
        for item in accepted:
            shutil.copytree(work / item['spec']['id'], staged / item['spec']['id'])
        factory.write_lineage(state, staged)
        (staged / 'README.md').write_text('# Multi-rule factory pack\n\nGenerated with `python experiments/multi-rule/run.py --seed 31 --count 40`. See [quality card](../../docs/multi-rule-quality-card.md).\n')
        check = factory.lineage_check(staged)
        if not check['ok']:
            raise RuntimeError(f'lineage check failed: {check}')
        if PACK.exists():
            raise RuntimeError(f'{PACK} already exists; refusing to overwrite')
        staged.rename(PACK)
    print(f'{SOURCE}: wrote {len(accepted)} tasks; lineage OK')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=31)
    parser.add_argument('--count', type=int, default=40)
    parser.add_argument('--verify-only', action='store_true')
    parser.add_argument('--workdir', default=None)
    args = parser.parse_args()
    if args.verify_only:
        verify()
    else:
        run(args.seed, args.count, args.workdir or tempfile.mkdtemp(prefix='honestenv-multi-rule-'))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        sys.exit(1)
