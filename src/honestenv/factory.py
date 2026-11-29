"""A deterministic, resumable single-domain SQL candidate funnel.

Candidates are specifications, not released benchmark tasks. Quality review is
explicitly pending and must happen before distribution.
"""
import hashlib
import json
import os
import random
from datetime import datetime, timezone
import tempfile

GENERATOR_VERSION = '1'
from pathlib import Path


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def generate(seed, count):
    if count < 0:
        raise ValueError('count must be nonnegative')
    rng = random.Random(seed)
    for i in range(count):
        family = rng.randrange(max(2, count // 3))
        yield {'id': f'{seed}-{i}', 'source': 'parameterized-sql-v1',
               'family_id': f'window-{family}', 'structure': f'{family % 2}-' + _hash(['sql-template', i % 50]),
               'parameters': {'window': rng.randrange(1, 366), 'threshold': rng.randrange(1, 10001)}}


def run(seed, count, checkpoint, *, eval_fraction=0.2):
    """Persist an atomic checkpoint per candidate; reject incompatible resumes."""
    if not 0 <= eval_fraction <= 1:
        raise ValueError('eval_fraction must be between zero and one')
    path = Path(checkpoint)
    tmp = path.with_name(path.name + '.tmp')
    tmp.unlink(missing_ok=True)
    config = {'seed': seed, 'count': count, 'eval_fraction': eval_fraction, 'version': 1}
    if path.exists():
        try:
            state = json.loads(path.read_text())
        except json.JSONDecodeError as exc:
            raise ValueError('checkpoint is corrupted') from exc
        if state['config'] != config:
            raise ValueError('checkpoint configuration mismatch')
    else:
        state = {'config': config, 'cursor': 0, 'accepted': [], 'excluded': []}
    candidates = list(generate(seed, count))
    seen_content = {_hash(x['parameters']) for x in state['accepted']}
    seen_structures = {x['structure'] for x in state['accepted']}
    for candidate in candidates[state['cursor']:]:
        content = _hash(candidate['parameters'])
        if content in seen_content:
            state['excluded'].append({'id': candidate['id'], 'reason': 'duplicate_content'})
        elif candidate['structure'] in seen_structures:
            state['excluded'].append({'id': candidate['id'], 'reason': 'duplicate_structure'})
        else:
            seen_content.add(content)
            seen_structures.add(candidate['structure'])
            value = int(_hash([seed, candidate['family_id']])[:16], 16) / 2**64
            candidate['split'] = 'eval' if value < eval_fraction else 'train'
            candidate['quality'] = 'pending_manual_review'
            state['accepted'].append(candidate)
        state['cursor'] += 1
        state['counts'] = {'generated': state['cursor'], 'accepted': len(state['accepted']), 'excluded': len(state['excluded'])}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(state, sort_keys=True, indent=2) + '\n')
        os.replace(tmp, path)
    if not path.exists():
        state['counts'] = {'generated': 0, 'accepted': 0, 'excluded': 0}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(state, sort_keys=True, indent=2) + '\n')
        os.replace(tmp, path)
    return state


def materialize(spec, out_dir):
    """Render a deterministic SQL task with an independent Python oracle."""
    root = Path(out_dir)
    for name in ('environment', 'tests', 'solution'):
        (root / name).mkdir(parents=True, exist_ok=True)
    window = int(spec['parameters']['window'])
    threshold = int(spec['parameters']['threshold'])
    if window < 1 or threshold < 1:
        raise ValueError('parameters must be positive')
    top = (spec['structure'].startswith('1-') if spec['structure'].startswith(('0-', '1-'))
           else int(_hash(spec['structure'])[:2], 16) % 2 == 1)
    k = window % 4 + 1
    if top:
        description = f'Return (user, total) for the top {k} users by total amount at least {threshold}, ordered by total descending then user ascending.'
        query = f'SELECT user, SUM(amount) AS total FROM events GROUP BY user HAVING SUM(amount) >= {threshold} ORDER BY total DESC, user ASC LIMIT {k};'
    else:
        description = f'Return (user, day, rolling) for each row, where rolling is the sum for that user over the current and preceding {window - 1} days; retain rows whose rolling sum is at least {threshold}, ordered by user then day.'
        query = f'SELECT user, day, rolling FROM (SELECT user, day, SUM(amount) OVER (PARTITION BY user ORDER BY day RANGE BETWEEN {window - 1} PRECEDING AND CURRENT ROW) AS rolling FROM events) WHERE rolling >= {threshold} ORDER BY user, day;'
    files = {
        'task.toml': '''schema_version = "1.4"\nartifacts = ["/app/query.sql"]\n\n[metadata]\ncategory = "data-processing"\ntags = ["sql", "sqlite"]\n\n[verifier]\nenvironment_mode = "separate"\ntimeout_sec = 60.0\n\n[agent]\ntimeout_sec = 120.0\nuser = "agent"\n\n[environment]\nnetwork_mode = "no-network"\ncpus = 1\nmemory_mb = 512\nstorage_mb = 1024\n''',
        'instruction.md': f'# SQL aggregation\n\nWrite a SQLite SELECT statement to /app/query.sql. The table events(user INTEGER, day INTEGER, amount INTEGER) has unique (user, day) rows. {description}\n',
        'environment/Dockerfile': 'FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b\nRUN useradd --create-home agent && mkdir -p /app && chown agent:agent /app\nWORKDIR /app\n',
        'solution/solve.sh': f"#!/bin/sh\nset -eu\ncat > /app/query.sql <<'SQL'\n{query}\nSQL\n",
        'tests/test.sh': f'''#!/bin/sh
set -eu
mkdir -p /logs/verifier
echo 0 > /logs/verifier/reward.txt
if python /tests/verify.py /app/query.sql; then
    echo 1 > /logs/verifier/reward.txt
fi
''',
        'tests/verify.py': f'''import sqlite3
from pathlib import Path

window, threshold, k, top = {window}, {threshold}, {k}, {top}
fixtures = [
    [(1, 1, 2), (1, 3, threshold), (2, 1, threshold), (2, 4, 1), (3, 2, threshold + 1)],
    [(u, d, (threshold * (u + d) + window) % (threshold + 3)) for u in range(1, 6) for d in (1, 2, window + 2)],
]
query = Path('/app/query.sql').read_text()
for rows in fixtures:
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE events(user INTEGER, day INTEGER, amount INTEGER)')
    db.executemany('INSERT INTO events VALUES (?, ?, ?)', rows)
    if top:
        totals = {{u: sum(a for x, _, a in rows if x == u) for u, _, _ in rows}}
        expected = sorted(((u, v) for u, v in totals.items() if v >= threshold), key=lambda x: (-x[1], x[0]))[:k]
    else:
        expected = []
        for u, d, _ in sorted(rows):
            total = sum(a for x, day, a in rows if x == u and d - window + 1 <= day <= d)
            if total >= threshold:
                expected.append((u, d, total))
    assert db.execute(query).fetchall() == expected
'''}
    for name, content in files.items():
        target = root / name
        target.write_text(content, encoding='utf-8')
        if name.endswith('.sh'):
            target.chmod(0o755)
    return root


def _docker_gates(root, *, keep_images=False):
    from .package import load
    from .probes import Case
    from .runner import DockerRunner, NopCase, _docker_case
    import time
    package = load(root)
    runner = DockerRunner()
    tag = 'honestenv-funnel-' + package.content_hash[:12]
    timeout = 120
    try:
        build = runner.build(package.root / 'environment', tag, timeout)
        if build.returncode:
            raise RuntimeError('build: ' + build.stderr)
        oracle = Case('oracle', 'baseline', 'must-accept', 'reference solution', lambda _: None)
        result = {}
        for case in (oracle, NopCase()):
            result[case.name] = _docker_case(runner, package, case, tag, timeout, 2, time.monotonic() + 600, 'none')
        return result
    finally:
        if not keep_images:
            runner.rm(tag, timeout, image=True)


def funnel(seed, count, workdir, checkpoint, *, keep_images=False):
    """Run and checkpoint each candidate stage; retry interrupted stages on resume."""
    import time
    from .cli import check_task
    root, path = Path(workdir).resolve(), Path(checkpoint)
    config = {'seed': seed, 'count': count, 'workdir': str(root), 'keep_images': keep_images, 'version': 1}
    if path.exists():
        state = json.loads(path.read_text())
        if state['config'] != config:
            raise ValueError('checkpoint configuration mismatch')
    else:
        state = {'config': config, 'items': [], 'stages': {}}
    def save():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + '.tmp')
        tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + '\n')
        os.replace(tmp, path)
    candidates = list(generate(seed, count))
    if not state['items']:
        state['items'] = [{'spec': spec, 'stages': {}, 'reason': None} for spec in candidates]
        save()
    stages = ('generate', 'deduplicate', 'materialize', 'static', 'docker', 'stability', 'split')
    for stage in stages:
        for index, item in enumerate(state['items']):
            if item['reason'] or stage in item['stages']:
                continue
            start = time.monotonic()
            spec = item['spec']
            reason = None
            data = {}
            try:
                if stage == 'deduplicate':
                    previous = [x for x in state['items'][:index] if x['stages'].get('deduplicate', {}).get('passed')]
                    if any(_hash(x['spec']['parameters']) == _hash(spec['parameters']) for x in previous):
                        reason = 'duplicate_content'
                    elif any(x['spec']['structure'] == spec['structure'] for x in previous):
                        reason = 'duplicate_structure'
                elif stage == 'materialize':
                    materialize(spec, root / spec['id'])
                elif stage == 'static':
                    report = check_task(root / spec['id'], static_only=True)
                    if not report.passed:
                        reason = 'static_failed:' + ','.join(g.name for g in report.gates if not g.passed)
                elif stage == 'docker':
                    data = _docker_gates(root / spec['id'], keep_images=keep_images)
                    for name, expected in (('oracle', 1), ('nop', 0)):
                        result = data[name]
                        if (result['status'] != 'checked' or result['reward'] != expected
                                or not result['evidence'].startswith('solve rc=0;')
                                or any(rc != 0 for rc in result['test_rcs'])):
                            reason = f'docker_{name}_failed:{result["status"]}'
                            break
                elif stage == 'stability':
                    data = {name: item['stages']['docker']['data'][name]['rewards'] for name in ('oracle', 'nop')}
                    if any(len(v) != 2 or len(set(v)) != 1 for v in data.values()):
                        reason = 'unstable_rewards'
                elif stage == 'split':
                    data = {'split': 'eval' if int(_hash([seed, spec['family_id']])[:16], 16) / 2**64 < 0.2 else 'train',
                            'quality': 'pending_manual_review'}
            except (OSError, ValueError, RuntimeError) as exc:
                reason = f'{stage}_error:{type(exc).__name__}:{exc}'
            item['stages'][stage] = {'passed': reason is None, 'seconds': time.monotonic() - start, 'data': data}
            item['reason'] = reason
            save()
        records = [x['stages'][stage] for x in state['items'] if stage in x['stages']]
        reasons = {}
        for x in state['items']:
            if stage in x['stages'] and x['reason'] and not x['stages'][stage]['passed']:
                reasons[x['reason']] = reasons.get(x['reason'], 0) + 1
        state['stages'][stage] = {'input': len(records), 'passed': sum(x['passed'] for x in records), 'excluded': reasons, 'seconds': sum(x['seconds'] for x in records)}
        save()
    return state


def _write_lineage(root, data):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=root, delete=False) as f:
        name = f.name
        json.dump(data, f, indent=2)
        f.write('\n')
    try:
        os.replace(name, root / 'lineage.json')
    finally:
        Path(name).unlink(missing_ok=True)


def write_lineage(state, pack_dir, *, created_at=None):
    tasks, excluded = [], []
    for item in state['items']:
        spec = item['spec']
        if item['reason']:
            stage = next(k for k, v in item['stages'].items() if not v['passed'])
            excluded.append({'id': spec['id'], 'stage': stage, 'reason': item['reason']})
        elif item['stages'].get('split', {}).get('passed'):
            tasks.append({'id': spec['id'], 'family_id': spec['family_id'],
                          'structure': spec['structure'], 'template': spec['structure'].split('-', 1)[0],
                          'parameters_sha256': _hash(spec['parameters']),
                          'split': item['stages']['split']['data']['split']})
    data = {'generator': 'parameterized-sql-v1', 'generator_version': GENERATOR_VERSION,
            'seed': state['config']['seed'], 'count_requested': state['config']['count'],
            'created_at': created_at or datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
            'tasks': tasks, 'excluded': excluded, 'exposure_log': []}
    _write_lineage(pack_dir, data)
    return data


def _read_lineage(pack_dir):
    try:
        data = json.loads((Path(pack_dir) / 'lineage.json').read_text(encoding='utf-8'))
        if not isinstance(data, dict) or not all(isinstance(data[k], list) for k in ('tasks', 'excluded', 'exposure_log')):
            raise ValueError('invalid manifest')
        if any(not isinstance(data[k], str) or not data[k] for k in ('generator', 'generator_version', 'created_at')) or any(type(data[k]) is not int for k in ('seed', 'count_requested')):
            raise ValueError('invalid manifest metadata')
        for task in data['tasks']:
            if any(not isinstance(task[k], str) or not task[k] for k in ('id', 'family_id', 'structure', 'template', 'parameters_sha256', 'split')) or task['split'] not in ('train', 'eval'):
                raise ValueError('invalid task')
        for entry in data['exposure_log']:
            if any(not isinstance(entry[k], str) for k in ('at', 'split', 'actor', 'note')) or entry['split'] not in ('train', 'eval', 'all'):
                raise ValueError('invalid exposure')
        return data
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f'invalid or missing lineage manifest: {exc}') from exc


def lineage_check(pack_dir):
    data = _read_lineage(pack_dir)
    counts = {'train': 0, 'eval': 0, 'per_template': {}, 'per_family': {}}
    violations = []
    for task in data['tasks']:
        split = task['split']
        counts[split] += 1
        for field, key in (('per_template', 'template'), ('per_family', 'family_id')):
            group = counts[field].setdefault(task[key], {'train': 0, 'eval': 0})
            group[split] += 1
    for key in ('family_id', 'parameters_sha256', 'structure'):
        groups = {}
        for task in data['tasks']:
            groups.setdefault(task[key], set()).add(task['split'])
        violations.extend(f'{key} {value} occurs across splits' for value, splits in groups.items() if len(splits) > 1)
    missing = [key for key, v in counts['per_template'].items() if v['eval'] and not v['train']]
    if missing:
        violations.append('eval templates not present in train: ' + ', '.join(missing))
    return {'ok': not violations, 'violations': violations, 'counts': counts}


def record_exposure(pack_dir, *, split, actor, note):
    if split not in ('train', 'eval', 'all'):
        raise ValueError('split must be train, eval, or all')
    if not isinstance(actor, str) or not isinstance(note, str):
        raise ValueError('actor and note must be strings')
    data = _read_lineage(pack_dir)
    entry = {'at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
             'split': split, 'actor': actor, 'note': note}
    data['exposure_log'].append(entry)
    _write_lineage(pack_dir, data)
    return {**entry, **({'warning': 'eval split exposed; hold-out status changed'} if split in ('eval', 'all') else {})}
