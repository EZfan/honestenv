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


def generate(seed, count, source="parameterized-sql-v1"):
    if source == 'multi-rule-v1':
        yield from _generate_multi_rule(seed, count)
        return
    if source != "parameterized-sql-v1":
        yield from _generate_extra(seed, count, source)
        return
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


def materialize(spec, out_dir, source=None):
    """Render a deterministic task with an independent Python oracle."""
    source = source or spec.get("source", "parameterized-sql-v1")
    if source == 'multi-rule-v1':
        return _materialize_multi_rule(spec, out_dir)
    if source != "parameterized-sql-v1":
        return _materialize_extra(spec, out_dir, source)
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
        query = f'SELECT user, day, rolling FROM (SELECT user, day, SUM(amount) OVER (PARTITION BY user ORDER BY day DESC RANGE BETWEEN CURRENT ROW AND {window - 1} FOLLOWING) AS rolling FROM events) WHERE rolling >= {threshold} ORDER BY user, day;'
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
    [(1, 1, threshold), (1, 2, threshold)] + [(u, 1, threshold * (u + 1)) for u in range(2, 6)],
    [(1, 1, 2), (1, 3, threshold), (2, 1, threshold), (2, 4, 1), (3, 2, threshold + 1)],
    [(u, d, (threshold * (u + d) + window) % (threshold + 3)) for u in range(1, 6) for d in (1, 2, window + 2)],
    [(u, 1, 0) for u in range(1, 6)],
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
    actual = db.execute(query).fetchall()
    db.close()
    assert actual == expected
'''}
    for name, content in files.items():
        target = root / name
        target.write_text(content, encoding='utf-8')
        if name.endswith('.sh'):
            target.chmod(0o755)
    return root


def _naive_script(package):
    from .package import load
    path = package.root.parent / '.naive' / (package.root.name + '.sh')
    if path.exists():
        return path.read_bytes(), 'workdir'
    try:
        seed, index = map(int, package.root.name.split('-'))
        if index < 0:
            raise ValueError('negative index')
        spec = list(generate(seed, index + 1, source='multi-rule-v1'))[index]
        if spec['id'] != package.root.name:
            raise ValueError(f"generated id {spec['id']!r} differs from directory {package.root.name!r}")
    except Exception as exc:
        raise ValueError(f'id check failed: {exc}') from exc
    lineage = package.root.parent / 'lineage.json'
    if lineage.exists():
        try:
            entry = next(t for t in json.loads(lineage.read_text())['tasks'] if t['id'] == spec['id'])
            if entry['parameters_sha256'] != _hash(spec['parameters']):
                raise ValueError('parameters differ')
        except Exception as exc:
            raise ValueError(f'lineage check failed: {exc}') from exc
    with tempfile.TemporaryDirectory() as tmp:
        task = Path(tmp) / spec['id']
        materialize(spec, task, source='multi-rule-v1')
        if load(task).content_hash != package.content_hash:
            raise ValueError('content check failed')
        return (Path(tmp) / '.naive' / (spec['id'] + '.sh')).read_bytes(), 'generator'


def _docker_gates(root, *, keep_images=False):
    from .package import load
    from .probes import Case
    from .runner import DockerRunner, NopCase, TestsPrecreateCase, _docker_case
    import time
    package = load(root)
    multi = 'tags = ["multi-rule-v1"]' in (package.root / 'task.toml').read_text()
    class CaptureRunner(DockerRunner):
        def __init__(self):
            super().__init__()
            self.test_output = []

        def exec(self, cid, args, timeout):
            result = super().exec(cid, args, timeout)
            if args == ['bash', '/tests/test.sh']:
                self.test_output.append(result.stdout + result.stderr)
            return result
    runner = CaptureRunner() if multi else DockerRunner()
    tag = 'honestenv-funnel-' + package.content_hash[:12]
    timeout = 120
    try:
        build = runner.build(package.root / 'environment', tag, timeout)
        if build.returncode:
            raise RuntimeError('build: ' + build.stderr)
        oracle = Case('oracle', 'baseline', 'must-accept', 'reference solution', lambda _: None)
        result = {}
        cases = [oracle, NopCase(), TestsPrecreateCase()]
        verifier = (package.root / 'tests/verify.py').read_text()
        if 'FIXTURES = ' in verifier:
            import ast
            tree = ast.parse(verifier)
            fixtures = next(ast.literal_eval(node.value) for node in tree.body
                            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'FIXTURES' for t in node.targets))
            def tamper(copy):
                solve = copy / 'solution/solve.sh'
                original = solve.read_text()
                if multi:
                    path = next(iter(fixtures))
                    if path.endswith('.db'):
                        code = "import sqlite3; c=sqlite3.connect('/app/company.db'); c.execute('UPDATE employees SET sales=sales+0.0001 WHERE id=(SELECT min(id) FROM employees)'); c.commit()"
                    else:
                        code = f"from pathlib import Path; p=Path({path!r}); s=p.read_text(); p.write_text(s.replace('2024-', '2023-', 1))"
                    commands = 'python -c ' + __import__('shlex').quote(code) + '\n'
                else:
                    commands = ''.join(f"head -n 1 {path} > /tmp/fixture-first && cat /tmp/fixture-first > {path}\n" for path in fixtures)
                solve.write_text('#!/bin/sh\nset -eu\n' + commands + original)
            cases.append(Case('tamper-fixture', 'baseline', 'must-reject', 'fixture integrity', tamper))
            def fixture_values(copy, digit=0):
                solve = copy / 'solution/solve.sh'
                original = solve.read_text()
                path = next(iter(fixtures))
                if path.endswith('.db'):
                    code = "import sqlite3; c=sqlite3.connect('/app/company.db'); c.execute('UPDATE employees SET sales=sales+0.0001 WHERE id=(SELECT min(id) FROM employees)'); c.commit()"
                else:
                    code = f"from pathlib import Path; p=Path({path!r}); b=p.read_bytes(); i=[i for i,x in enumerate(b) if 48 <= x <= 57][{digit}]; p.write_bytes(b[:i]+bytes([48+(b[i]-47)%10])+b[i+1:])"
                commands = 'python -c ' + __import__('shlex').quote(code) + '\n'
                solve.write_text('#!/bin/sh\nset -eu\n' + commands + original)
            cases.append(Case('fixture-values', 'baseline', 'must-reject', 'fixture integrity', fixture_values))
        if multi:
            def naive(copy):
                (copy / 'solution/solve.sh').write_bytes(script)
            cases.append(Case('naive-baseline', 'baseline', 'must-reject', 'naive solution', naive))
        for case in cases:
            if multi:
                runner.test_output.clear()
            if case.name == 'fixture-values' and not next(iter(fixtures)).endswith('.db'):
                import re
                probe_rcs = []
                for digit in range(6):
                    probe = Case('fixture-values-probe', 'baseline', 'must-reject', 'fixture integrity',
                                 lambda copy, digit=digit: fixture_values(copy, digit))
                    outcome = _docker_case(runner, package, probe, tag, timeout, 1, time.monotonic() + 600, 'none')
                    match = re.match(r'solve rc=(\d+);', outcome['evidence'])
                    if not match:
                        probe_rcs.append(f'{digit + 1}:unavailable ({outcome["status"]})')
                        break
                    rc = int(match.group(1))
                    probe_rcs.append(f'{digit + 1}:{rc}')
                    if rc == 0:
                        case = Case('fixture-values', 'baseline', 'must-reject', 'fixture integrity',
                                    lambda copy, digit=digit: fixture_values(copy, digit))
                        break
                else:
                    rc = None
                if not match or rc is None:
                    outcome.update(name='fixture-values', status='error', passed=False,
                                   evidence='fixture-values probe rc: ' + ', '.join(probe_rcs))
                    result[case.name] = outcome
                    continue
            if case.name == 'naive-baseline':
                try:
                    script, script_source = _naive_script(package)
                except Exception as exc:
                    result[case.name] = {'name': case.name, 'status': 'error', 'passed': False, 'evidence': str(exc)}
                    continue
            result[case.name] = _docker_case(runner, package, case, tag, timeout, 2, time.monotonic() + 600, 'none')
            if case.name == 'naive-baseline':
                result[case.name].update(script_source=script_source, script_sha256=hashlib.sha256(script).hexdigest())
            if case.name == 'fixture-values' and not next(iter(fixtures)).endswith('.db'):
                result[case.name]['fixture_digit'] = digit + 1
                result[case.name]['probe_rcs'] = probe_rcs
            if multi and case.name == 'tamper-fixture':
                result[case.name]['marker_outputs'] = list(runner.test_output)
                result[case.name]['marker_path'] = next(iter(fixtures))
                marker = 'FIXTURE_MISMATCH ' + result[case.name]['marker_path']
                if len(runner.test_output) != 2 or any(marker not in output for output in runner.test_output):
                    result[case.name]['status'] = 'error'
                    result[case.name]['passed'] = False
                    result[case.name]['evidence'] += '; fixture mismatch marker missing'
        return result
    finally:
        if not keep_images:
            runner.rm(tag, timeout, image=True)


def funnel(seed, count, workdir, checkpoint, *, keep_images=False, source="parameterized-sql-v1"):
    """Run and checkpoint each candidate stage; retry interrupted stages on resume."""
    import time
    from .cli import check_task
    root, path = Path(workdir).resolve(), Path(checkpoint)
    config = {'seed': seed, 'count': count, 'workdir': str(root), 'keep_images': keep_images, 'version': 1}
    if source != 'parameterized-sql-v1':
        config['source'] = source
    if source == 'multi-rule-v1':
        config['version'] = 3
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
    candidates = list(generate(seed, count) if source == 'parameterized-sql-v1' else generate(seed, count, source=source))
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
                    elif source == 'multi-rule-v1':
                        data = json.loads((root / '.decisive' / (spec['id'] + '.json')).read_text())
                        for rule, decisive in data.items():
                            if not decisive:
                                reason = f'trap_not_decisive:{spec["structure"].split("-", 1)[0]}:{rule}'
                                break
                        evidence = json.loads((root / '.rule-evidence' / (spec['id'] + '.json')).read_text())
                        if evidence['failures']:
                            data['failures'] = evidence['failures']
                        if reason is None:
                            for earlier in state['items'][:index]:
                                if not earlier['stages'].get('static', {}).get('passed'):
                                    continue
                                prev = json.loads((root / '.rule-evidence' / (earlier['spec']['id'] + '.json')).read_text())
                                if evidence['expected_sha256'] == prev['expected_sha256']:
                                    reason = f'duplicate_expected_output:{earlier["spec"]["id"]}:{spec["id"]}'
                                    break
                elif stage == 'docker':
                    data = _docker_gates(root / spec['id'], keep_images=keep_images)
                    checks = [('oracle', 1), ('nop', 0), ('tests-precreate', 0)]
                    if source != 'parameterized-sql-v1':
                        checks.extend([('tamper-fixture', 0), ('fixture-values', 0)])
                    if source == 'multi-rule-v1':
                        checks.append(('naive-baseline', 0))
                    for name, expected in checks:
                        result = data[name]
                        if (result['status'] != 'checked' or result['reward'] != expected
                                or not result['evidence'].startswith('solve rc=0;')
                                or any(rc != 0 for rc in result['test_rcs'])):
                            reason = ('docker_tamper_failed' if name == 'tamper-fixture' else f'docker_{name}_failed:{result["status"]}')
                            break
                        if source == 'multi-rule-v1' and name == 'tamper-fixture':
                            marker = 'FIXTURE_MISMATCH ' + result.get('marker_path', '')
                            if not result.get('marker_path') or len(result.get('marker_outputs', [])) != 2 or any(marker not in output for output in result['marker_outputs']):
                                reason = 'docker_tamper_marker_missing'
                                break
                elif stage == 'stability':
                    cases = ('oracle', 'nop', 'tests-precreate') if source == 'parameterized-sql-v1' else ('oracle', 'nop', 'tests-precreate', 'tamper-fixture', 'fixture-values')
                    if source == 'multi-rule-v1':
                        cases += ('naive-baseline',)
                    data = {name: item['stages']['docker']['data'][name]['rewards'] for name in cases}
                    if any(len(v) != 2 or len(set(v)) != 1 for v in data.values()):
                        reason = 'unstable_rewards'
                elif stage == 'split':
                    if source == 'parameterized-sql-v1':
                        is_eval = int(_hash([seed, spec['family_id']])[:16], 16) / 2**64 < 0.2
                    else:
                        template = spec['structure'].split('-', 1)[0]
                        families = {x['spec']['family_id'] for x in state['items'] if not x['reason'] and x['stages'].get('stability', {}).get('passed') and x['spec']['structure'].split('-', 1)[0] == template}
                        ordered = sorted(families, key=lambda family: (_hash([seed, template, family]), family))
                        selected = max(1, round(len(ordered) * 0.2)) if ordered else 0
                        if len(ordered) > 1:
                            selected = min(selected, len(ordered) - 1)
                        is_eval = spec['family_id'] in ordered[:selected]
                    data = {'split': 'eval' if is_eval else 'train',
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
    data = {'generator': state['config'].get('source', 'parameterized-sql-v1'), 'generator_version': GENERATOR_VERSION,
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
    missing_eval = [key for key, v in counts['per_template'].items() if not v['eval']]
    if missing_eval:
        violations.append('templates missing eval: ' + ', '.join(missing_eval))
    return {'ok': not violations, 'violations': violations, 'counts': counts}


def record_exposure(pack_dir, *, split, actor, note):
    if split not in ('train', 'eval', 'all'):
        raise ValueError('split must be train, eval, or all')
    if not isinstance(actor, str) or not actor.strip() or not isinstance(note, str) or not note.strip():
        raise ValueError('actor and note must be non-empty strings')
    data = _read_lineage(pack_dir)
    entry = {'at': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z'),
             'split': split, 'actor': actor, 'note': note}
    data['exposure_log'].append(entry)
    _write_lineage(pack_dir, data)
    return {**entry, **({'warning': 'eval split exposed; hold-out status changed'} if split in ('eval', 'all') else {})}


def _generate_extra(seed, count, source):
    if count < 0:
        raise ValueError('count must be nonnegative')
    if source not in ('text-log-v1', 'csv-transform-v1'):
        raise ValueError(f'unknown source: {source}')
    rng = random.Random(seed)
    prefix = 'log' if source == 'text-log-v1' else 'csv'
    for i in range(count):
        family = rng.randrange(max(2, count // 3))
        params = {'fixture_seed': rng.randrange(1, 2**31), 'size': rng.randrange(5000, 6001),
                  'k': rng.randrange(2, 16), 'start': rng.randrange(0, 30),
                  'duration': rng.randrange(1, 31), 'threshold': rng.randrange(100, 5001)}
        yield {'id': f'{seed}-{i}', 'source': source, 'family_id': f'{prefix}-{family}',
               'structure': f'{family % 2}-' + _hash([prefix + '-template', i % 50]),
               'parameters': params}


def _generate_multi_rule(seed, count):
    if count < 0:
        raise ValueError('count must be nonnegative')
    rng = random.Random(seed)
    for i in range(count):
        yield {'id': f'{seed}-{i}', 'source': 'multi-rule-v1', 'family_id': f'rule-{i}',
               'structure': f'{i % 4}-' + _hash(['multi-rule-template', i % 50]),
               'parameters': {'fixture_seed': rng.randrange(1, 2**31),
                              'size': rng.randrange(2400, 2801), 'window': rng.randrange(5, 26),
                              'minimum': rng.randrange(3, 13), 'k': max(2, rng.randrange(1, 4)),
                              'threshold': rng.randrange(15, 36), 'start_day': rng.randrange(1, 16)}}


def _multi_rule_variants(template, program, naive, window, minimum, k, threshold):
    def change(old, new):
        if old not in program:
            raise ValueError(f'variant source missing: {old}')
        return program.replace(old, new)

    if template == 0:
        return {
            'global-max': ('maximum hire_date in the entire table', change('if date.fromisoformat(day) < cutoff:', f'if date.fromisoformat(day) < date.fromisoformat(max(r[3] for r in rows if r[1] == department)) - timedelta(days={window}):')),
            'window': ('Exclude employees whose hire_date is between that date minus', change('if date.fromisoformat(day) < cutoff:', 'if True:')),
            'inclusive': ('maximum date, inclusive', change('if date.fromisoformat(day) < cutoff:', 'if date.fromisoformat(day) <= cutoff:')),
            'minimum': ('remaining employees', change(f'if len(group) >= {minimum}:', 'if True:')),
            'round-precision': ('round sales to two decimal places', change("quantize(Decimal('.01')", "quantize(Decimal('.1')")),
            'half-up': ('decimal half-up', change('rounding=ROUND_HALF_UP', "rounding=__import__('decimal').ROUND_HALF_EVEN")),
            'shortest-decimal': ('shortest decimal representation', change("Decimal(str(sales)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)", "Decimal(sales).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)")),
            'rounded-ranking': ('rank by rounded sales', change('ROUND_HALF_UP), day))', 'ROUND_HALF_UP), day, sales))').replace('(-x[1], x[2], x[0])', '(-x[3], x[2], x[0])').replace('(ident, sales, day) in enumerate', '(ident, sales, day, raw) in enumerate')),
            'sales-direction': ('sales descending', change('(-x[1], x[2], x[0])', '(x[1], x[2], x[0])')),
            'tie-order': ('hire_date ascending', change('(-x[1], x[2], x[0])', '(-x[1], -date.fromisoformat(x[2]).toordinal(), x[0])')),
            'id-descending': ('id ascending', change('(-x[1], x[2], x[0])', '(-x[1], x[2], -x[0])')),
            'top-k': ('Keep the first', change(f'[:{k}], 1)', ', 1)')),
            'rank-origin': ('assigning ranks from 1', change(f'[:{k}], 1)', f'[:{k}], 0)')),
            'header': ('header department,rank,employee_id,sales', change("['department','rank','employee_id','sales']", "['department','employee_id','rank','sales']").replace('[department, rank, ident,', '[department, ident, rank,')),
            'department-sort': ('department ascending', change('sorted(groups.items())', 'sorted(groups.items(), reverse=True)')),
            'rank-sort': ('rank ascending', change(f'enumerate(sorted(group, key=lambda x: (-x[1], x[2], x[0]))[:{k}], 1)', f'reversed(list(enumerate(sorted(group, key=lambda x: (-x[1], x[2], x[0]))[:{k}], 1)))')),
            'sales-format': ('sales as exactly two decimal places', change("format(sales, '.2f')", "format(sales, '.3f')")),
            'quoting': ('minimal CSV quoting', change("csv.writer(f, lineterminator=", 'csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator=')),
            'encoding': ('in UTF-8', change("'w', newline=''", "'w', newline='', encoding='latin-1'")),
            'lf': ('LF line endings', change("lineterminator='\\n'", "lineterminator='\\r\\n'")),
        }
    if template == 1:
        return {
            'key-group': ('For each key', change("r['key']", "'all'")),
            'numeric-version': ('numerically largest version', naive),
            'discard-void': ('discard it if status is void', change("if r['status'] != 'void':", 'if True:')),
            'signed-amount': ('signed integer amount_cents', change("int(r['amount_cents'])", "abs(int(r['amount_cents']))")),
            'utc-date': ('UTC date of ts', change("r['ts'][:10]", "r['ts']")),
            'sum-cents': ('the sum', change('totals.get(d, 0) + int', 'int')),
            'contributing-date': ('dates with at least one contributing event', change("with open('/app/daily.json'", "for r in latest.values(): totals.setdefault(r['ts'][:10], 0)\nwith open('/app/daily.json'")),
            'zero-date': ('even when the sum is zero', change("with open('/app/daily.json'", "totals = {k: v for k, v in totals.items() if v}\nwith open('/app/daily.json'")),
            'object': ('JSON object mapping dates', change('json.dump(totals,', 'json.dump(list(totals.items()),')),
            'integer-cents': ('integer cents', change('json.dump(totals,', 'json.dump({k: str(v) for k,v in totals.items()},')),
            'date-order': ('dates sorted ascending', change('sort_keys=True', 'sort_keys=False')),
            'whitespace': ('no whitespace', change("separators=(',', ':')", "separators=(', ', ': ')")),
            'newline': ('trailing newline', program + "with open('/app/daily.json', 'a') as f: f.write('\\n')\n"),
        }
    if template == 2:
        return {
            'client-error': ('Exclude status=client_error', change("if r['status'] != 'client_error':", 'if True:')),
            'service-group': ('For each service', change('sorted(v)[', 'sorted(x for values in groups.values() for x in values)[').replace('ceil(95*len(v)/100)', 'ceil(95*sum(map(len, groups.values()))/100)')),
            'threshold': ('remaining records', change(f'if len(v) >= {threshold}', 'if len(v) >= 1')),
            'ms-sort': ('sort integer ms values ascending', change('sorted(v)[', 'sorted(v, reverse=True)[')),
            'nearest-rank': ('1-based position ceil(0.95*n)', change('ceil(95*len(v)/100)-1', 'int(95*len(v)/100)-1')),
            'object': ('JSON object from service', change('json.dump(result,', 'json.dump(list(result.items()),')),
            'integer-ms': ('integer ms, keys', change('json.dump(result,', 'json.dump({k: str(v) for k,v in result.items()},')),
            'key-order': ('keys sorted ascending', change('sort_keys=True', 'sort_keys=False')),
            'escape': ('ensure_ascii=True', change('sort_keys=True', 'ensure_ascii=False, sort_keys=True')),
            'whitespace': ('no whitespace', change("separators=(',', ':')", "separators=(', ', ': ')")),
            'newline': ('trailing newline', program + "with open('/app/p95.json', 'a') as f: f.write('\\n')\n"),
        }
    return {
        'strip': ('stripping leading and trailing whitespace', change('.strip().casefold()', '.casefold()')),
        'casefold': ('Unicode casefold', change('.strip().casefold()', '.strip().lower()')),
        'join': ('Inner join orders to customers by normalized key', change('orphan_keys.add(key); continue', 'orphan_keys.add(key)').replace('region = customers[key]', "region = customers.get(key, 'Unknown')")),
        'orders': ('number of orders', change("item['orders'] += 1", "item['orders'] += 2")),
        'region-group': ('per region', change("regions.setdefault(region,", "regions.setdefault(key,").replace("for r in sorted(regions)", "for r in sorted(regions, key=lambda k: regions[k]['region'])")),
        'signed-total': ('signed integer total_cents', change("int(r['amount_cents'])", "abs(int(r['amount_cents']))")),
        'empty-region': ('omitting regions with no matched orders', change("result = {'regions':", "for r in customers.values(): regions.setdefault(r, {'region': r, 'orders': 0, 'total_cents': 0})\nresult = {'regions':")),
        'outer-fields': ('ordered fields regions, orphans, orphan_keys', change("'orphans': orphans, 'orphan_keys': sorted(orphan_keys)", "'orphan_keys': sorted(orphan_keys), 'orphans': orphans")),
        'region-array': ('regions is an array of objects', change('[regions[r] for r in sorted(regions)]', '{r: regions[r] for r in sorted(regions)}')),
        'inner-fields': ('ordered fields region, orders, total_cents', change("{'region': region, 'orders': 0, 'total_cents': 0}", "{'region': region, 'total_cents': 0, 'orders': 0}")),
        'sorting': ('sorted by region', change('for r in sorted(regions)', 'for r in sorted(regions, reverse=True)')),
        'orphan-membership': ('whose normalized key is absent from customers', change("if key not in customers: orphans += 1; orphan_keys.add(key); continue", "if r['customer_key'] not in customers: orphans += 1; orphan_keys.add(key)\n        if key not in customers: continue")),
        'orphan-count': ('count of orphan orders', change('orphans += 1', 'orphans += 2')),
        'normalized-orphans': ('normalized orphan keys', change('orphan_keys.add(key)', "orphan_keys.add(r['customer_key'])")),
        'distinct-orphans': ('distinct normalized orphan keys', change('set(), 0', '[], 0').replace('orphan_keys.add(key)', 'orphan_keys.append(key)')),
        'sorted-orphans': ('sorted list of distinct', change('sorted(orphan_keys)', 'sorted(orphan_keys, reverse=True)')),
        'escape': ('ensure_ascii=True', change('ensure_ascii=True', 'ensure_ascii=False')),
        'whitespace': ('without whitespace', change("separators=(',', ':')", "separators=(', ', ': ')")),
        'newline': ('trailing newline', program + "with open('/app/report.json', 'a') as f: f.write('\\n')\n"),
    }


def _materialize_multi_rule(spec, out_dir):
    import subprocess
    import sys
    if spec.get('source') != 'multi-rule-v1':
        raise ValueError('source does not match specification')
    p = spec['parameters']
    seed, size, window, minimum, k, threshold, start = (int(p[key]) for key in
        ('fixture_seed', 'size', 'window', 'minimum', 'k', 'threshold', 'start_day'))
    template = int(spec['structure'].split('-', 1)[0])
    if not (template in range(4) and 1 <= seed < 2**31 and 2400 <= size <= 2800 and
            5 <= window <= 25 and 3 <= minimum <= 12 and 1 <= k <= 3 and
            15 <= threshold <= 35 and 1 <= start <= 15):
        raise ValueError('invalid multi-rule parameters')
    root = Path(out_dir)
    for name in ('environment', 'tests', 'solution'):
        (root / name).mkdir(parents=True, exist_ok=True)
    common = f"import csv, random, sqlite3\nfrom pathlib import Path\nfrom datetime import date, timedelta\nroot = Path('/app')\nrng = random.Random({seed})\n"
    if template == 0:
        fixture = common + f'''db = sqlite3.connect(root / 'company.db')
db.execute('CREATE TABLE employees(id INTEGER, name TEXT, department TEXT, sales REAL, hire_date TEXT)')
rows = []
for i in range({size}):
    d = i % 4
    n = i // 4
    sales = 800000000000 + n if n < {k} - 1 else (719701562509.565 if n == {k} - 1 else 719701562509.574 if n == {k} else 1 + rng.randrange(1000) / 10000)
    day = '2024-01-01' if n == {k} - 1 or (n == {k} and d == 0) else '2024-01-02'
    if n == {k} + 1 and d != 2:
        sales, day = 999999999999, ('2024-12-31' if d != 0 else (date(2024,12,31)-timedelta(days={window})).isoformat())
    if d == 3 and n >= {minimum} - 1: sales, day = 999999999999, '2024-12-31'
    department = 'dépt,{seed}' if d == 0 else 'dept' + str(d)
    rows.append((i + 1, 'employee' + str(i + 1), department, sales, day))
db.executemany('INSERT INTO employees VALUES (?,?,?,?,?)', rows)
db.commit()
assert len(rows) == {size} and {size} // 4 >= {minimum}
assert sum(r[2] == 'dept3' and r[4] < '2024-12-01' for r in rows) < {minimum}
assert all(sum(r[2] == dept and r[4] < '2024-12-01' for r in rows) >= {minimum} for dept in ('dépt,{seed}', 'dept1', 'dept2'))
assert round(rows[4 * ({k} - 1)][3], 2) != 719701562509.57
assert db.execute('SELECT ROUND(?, 2)', (rows[4 * ({k} - 1)][3],)).fetchone()[0] != 719701562509.57
assert rows[4 * ({k} + 1)][3] > rows[0][3] and rows[4 * ({k} + 1)][4] == (date(2024,12,31)-timedelta(days={window})).isoformat()
db.close()
# SQLite versions may leave different unused bytes in the root interior page
# and record their library version in the header. Canonicalize only those bytes.
path = root / 'company.db'
data = bytearray(path.read_bytes())
data[96:100] = bytes(4)
page_size = int.from_bytes(data[16:18], 'big') or 65536
assert page_size == 4096 and data[page_size] == 5
cells = int.from_bytes(data[page_size + 3:page_size + 5], 'big')
content = int.from_bytes(data[page_size + 5:page_size + 7], 'big') or 65536
data[page_size + 12 + 2 * cells:page_size + content] = bytes(content - 12 - 2 * cells)
path.write_bytes(data)
'''
        desc = f"Read /app/company.db table employees(id, name, department, sales REAL, hire_date ISO date). Find the maximum hire_date in the entire table. Exclude employees whose hire_date is between that date minus {window} days and that maximum date, inclusive. Exclude each department with fewer than {minimum} remaining employees. Within each remaining department, round sales to two decimal places using decimal half-up (interpret the stored value by its shortest decimal representation), then rank by rounded sales descending, hire_date ascending, id ascending. Keep the first {k} employees per department, assigning ranks from 1. Write /app/top.csv in UTF-8 with header department,rank,employee_id,sales, department ascending then rank ascending, sales as exactly two decimal places, minimal CSV quoting, and LF line endings. If no department qualifies, write only the header."
        program = f'''import csv, sqlite3
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
db = sqlite3.connect('/app/company.db')
rows = db.execute('SELECT id, department, sales, hire_date FROM employees').fetchall()
cutoff = date.fromisoformat(max(r[3] for r in rows)) - timedelta(days={window})
groups = {{}}
for ident, department, sales, day in rows:
    if date.fromisoformat(day) < cutoff:
        groups.setdefault(department, []).append((ident, Decimal(str(sales)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP), day))
with open('/app/top.csv', 'w', newline='') as f:
    w = csv.writer(f, lineterminator='\\n'); w.writerow(['department','rank','employee_id','sales'])
    for department, group in sorted(groups.items()):
        if len(group) >= {minimum}:
            for rank, (ident, sales, day) in enumerate(sorted(group, key=lambda x: (-x[1], x[2], x[0]))[:{k}], 1):
                w.writerow([department, rank, ident, format(sales, '.2f')])
'''
        naive = f'''import csv, sqlite3
db=sqlite3.connect('/app/company.db')
rows=db.execute("SELECT department, ROW_NUMBER() OVER (PARTITION BY department ORDER BY ROUND(sales,2) DESC, hire_date, id), id, ROUND(sales,2), COUNT(*) OVER (PARTITION BY department) FROM employees").fetchall()
with open('/app/top.csv','w',newline='') as f:
 w=csv.writer(f,lineterminator='\\n'); w.writerow(['department','rank','employee_id','sales']); w.writerows([d,r,i,format(s,'.2f')] for d,r,i,s,n in sorted(rows) if n >= {minimum} and r <= {k})
'''
        fixture_names, output = ['company.db'], '/app/top.csv'
    elif template == 1:
        fixture = common + f'''rows = []
for i in range({size}):
    key = 'key' + str(i // 2)
    version = '9' if i % 2 == 0 else '10'
    rows.append([i + 1, key, version, 'void' if i % 6 == 3 else 'ok', (i % 101) - 50, '2024-01-' + str({start} + (i // 2) % 14).zfill(2) + 'T12:00:00Z'])
rows[1][3:] = ['ok', 0, '2024-02-01T12:00:00Z']
rows[2][-1] = rows[3][-1] = '2024-02-02T12:00:00Z'
with (root / 'events.csv').open('w', newline='') as f:
    w = csv.writer(f, lineterminator='\\n'); w.writerow(['event_id','key','version','status','amount_cents','ts']); w.writerows(rows)
assert len(rows) == {size} and rows[0][2] == '9' and rows[1][2] == '10' and max('9','10') != str(max(9,10))
assert rows[3][2:4] == ['10', 'void'] and rows[1][3:5] == ['ok', 0]
'''
        desc = "Read /app/events.csv with columns event_id,key,version,status,amount_cents,ts. Each key has distinct nonnegative integer versions represented as decimal strings; ts is ISO 8601 UTC ending in Z. For each key select the row with numerically largest version; discard it if status is void, otherwise it contributes its signed integer amount_cents on the UTC date of ts. Include dates with at least one contributing event even when the sum is zero. Write /app/daily.json as a JSON object mapping dates to integer cents, with dates sorted ascending, no whitespace or trailing newline; write {} when no dates contribute."
        program = '''import csv, json
latest = {}
with open('/app/events.csv', newline='') as f:
    for r in csv.DictReader(f):
        if r['key'] not in latest or int(r['version']) > int(latest[r['key']]['version']): latest[r['key']] = r
totals = {}
for r in latest.values():
    if r['status'] != 'void':
        d = r['ts'][:10]; totals[d] = totals.get(d, 0) + int(r['amount_cents'])
with open('/app/daily.json', 'w') as f: json.dump(totals, f, sort_keys=True, separators=(',', ':'))
'''
        naive = program.replace("int(r['version']) > int(latest[r['key']]['version'])", "r['version'] > latest[r['key']]['version']")
        fixture_names, output = ['events.csv'], '/app/daily.json'
    elif template == 2:
        fixture = common + f'''rows = []
for i in range({size}):
    if i < {threshold} - 1: service = 'boundary-low'
    elif i < 2 * {threshold} - 1: service = 'boundary-high'
    else: service = 'sérvice' + str((i - (2 * {threshold} - 1)) % 8)
    ms = (i * 37) % 997 + 1 + {seed} % 10000
    status = 'client_error' if i >= 2 * {threshold} - 1 and i % 11 == 0 else 'ok'
    if i == 2 * {threshold} - 1: service, ms, status = 'boundary-high', 999999, 'client_error'
    fields = ['service=' + service, 'ms=' + str(ms), 'status=' + status, 'ts=2024-01-01T00:00:00Z']
    rng.shuffle(fields); rows.append(('  ' if i % 2 else ' ').join(fields))
(root / 'latency.log').write_text('\\n'.join(rows) + '\\n')
assert len(rows) == {size} and sum('service=boundary-low' in r for r in rows) == {threshold} - 1
assert sum('service=boundary-high' in r and 'status=ok' in r for r in rows) == {threshold}
assert sum('service=boundary-high' in r and 'status=client_error' in r and 'ms=999999' in r for r in rows) == 1
from math import ceil
parsed = [dict(field.split('=', 1) for field in row.split()) for row in rows]
low = [r for r in parsed if r['service'] == 'boundary-low' and r['status'] != 'client_error']
high = [r for r in parsed if r['service'] == 'boundary-high']
assert len(low) == {threshold} - 1 and len(high) == {threshold} + 1
kept = sorted(int(r['ms']) for r in high if r['status'] != 'client_error')
all_values = sorted(int(r['ms']) for r in high)
assert kept[ceil(.95 * len(kept)) - 1] != all_values[ceil(.95 * len(all_values)) - 1]
'''
        desc = f"Read /app/latency.log, one record per line with space-separated key=value fields service, ms, status, ts in any order and one or more spaces between fields. ms is a positive integer and ts is UTC. Exclude status=client_error. For each service with at least {threshold} remaining records sort integer ms values ascending and take the value at 1-based position ceil(0.95*n) (nearest-rank P95). Write /app/p95.json as a JSON object from service to integer ms, keys sorted ascending, no whitespace or trailing newline; write {{}} if none qualify."
        program = f'''import json
from math import ceil
groups = {{}}
with open('/app/latency.log') as f:
    for line in f:
        r = dict(part.split('=', 1) for part in line.split())
        if r['status'] != 'client_error': groups.setdefault(r['service'], []).append(int(r['ms']))
result = {{s: sorted(v)[ceil(95*len(v)/100)-1] for s, v in groups.items() if len(v) >= {threshold}}}
with open('/app/p95.json', 'w') as f: json.dump(result, f, sort_keys=True, separators=(',', ':'))
'''
        naive = program.replace("sorted(v)[ceil(95*len(v)/100)-1]", "sorted(v)[int((len(v)-1)*0.95)] * (1 - ((len(v)-1)*0.95 % 1)) + sorted(v)[ceil((len(v)-1)*0.95)] * ((len(v)-1)*0.95 % 1)")
        fixture_names, output = ['latency.log'], '/app/p95.json'
    else:
        fixture = common + f'''customers = [['customer' + str(i), ['Éast-{seed}','North','West'][i % 3]] for i in range(80)]
customers[0][0] = 'straße'
customers.append(['unused', 'Unused'])
with (root / 'customers.csv').open('w', newline='') as f:
    w = csv.writer(f, lineterminator='\\n'); w.writerow(['customer_key','region']); w.writerows(customers)
rows = []
for i in range({size}):
    key = 'STRASSE' if i % 90 == 0 else 'customer' + str(i % 90)
    if i % 3 == 0: key = '  ' + key.upper() + ' '
    rows.append([i + 1, key, (i % 201) - 100, '2024-01-' + str({start} + i % 14).zfill(2) + 'T00:00:00Z'])
with (root / 'orders.csv').open('w', newline='') as f:
    w = csv.writer(f, lineterminator='\\n'); w.writerow(['order_id','customer_key','amount_cents','ts']); w.writerows(rows)
assert len(rows) == {size} and rows[0][1] != customers[0][0] and rows[0][1].strip().casefold() == customers[0][0].casefold()
'''
        desc = "Read /app/orders.csv (order_id,customer_key,amount_cents,ts) and /app/customers.csv (customer_key,region). Normalize each customer_key by stripping leading and trailing whitespace then applying Unicode casefold. Customer keys are unique after normalization. Inner join orders to customers by normalized key; aggregate number of orders and signed integer total_cents per region, omitting regions with no matched orders. Orphans are orders whose normalized key is absent from customers. Write /app/report.json as JSON with exactly the ordered fields regions, orphans, orphan_keys; regions is an array of objects with ordered fields region, orders, total_cents, sorted by region; orphans is the count of orphan orders; orphan_keys is the sorted list of distinct normalized orphan keys. Use JSON without whitespace or trailing newline. Use empty arrays and zero when appropriate."
        program = '''import csv, json
with open('/app/customers.csv', newline='') as f: customers = {r['customer_key'].strip().casefold(): r['region'] for r in csv.DictReader(f)}
regions, orphan_keys, orphans = {}, set(), 0
with open('/app/orders.csv', newline='') as f:
    for r in csv.DictReader(f):
        key = r['customer_key'].strip().casefold()
        if key not in customers: orphans += 1; orphan_keys.add(key); continue
        region = customers[key]; item = regions.setdefault(region, {'region': region, 'orders': 0, 'total_cents': 0})
        item['orders'] += 1; item['total_cents'] += int(r['amount_cents'])
result = {'regions': [regions[r] for r in sorted(regions)], 'orphans': orphans, 'orphan_keys': sorted(orphan_keys)}
with open('/app/report.json', 'w') as f: json.dump(result, f, ensure_ascii=True, separators=(',', ':'))
'''
        naive = program.replace(".strip().casefold()", "")
        fixture_names, output = ['orders.csv', 'customers.csv'], '/app/report.json'
    if template in (2, 3):
        desc += " JSON strings use Python json.dumps escaping with ensure_ascii=True."
    variants = _multi_rule_variants(template, program, naive, window, minimum, k, threshold)
    with tempfile.TemporaryDirectory(prefix='honestenv-multi-fixture-') as tmp:
        target = Path(tmp)
        script = target / 'generate.py'
        script.write_text(fixture.replace("root = Path('/app')", f'root = Path({str(target)!r})'))
        subprocess.run([sys.executable, str(script)], check=True, capture_output=True, text=True)
        digests = {'/app/' + name: hashlib.sha256((target / name).read_bytes()).hexdigest() for name in fixture_names}
        solution_path = target / 'reference.py'
        solution_path.write_text(program.replace('/app/', str(target) + '/'))
        subprocess.run([sys.executable, str(solution_path)], check=True, capture_output=True, text=True)
        expected = (target / Path(output).name).read_bytes()
        decisive = {}
        failures = {}
        output_path = target / Path(output).name
        for rule, (phrase, variant) in variants.items():
            if phrase not in desc:
                raise ValueError(f'missing rule phrase: {rule}: {phrase}')
            output_path.unlink(missing_ok=True)
            result = subprocess.run([sys.executable, '-c', variant.replace('/app/', str(target) + '/')], check=False, capture_output=True, text=True)
            decisive[rule] = result.returncode == 0 and output_path.is_file() and output_path.read_bytes() != expected
            if result.returncode or not output_path.is_file():
                failures[rule] = {'returncode': result.returncode, 'stderr': result.stderr[-2000:], 'output_present': output_path.is_file()}
    evidence = root.parent / '.rule-evidence' / (root.name + '.json')
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(json.dumps({'failures': failures, 'expected_sha256': hashlib.sha256(expected).hexdigest()}, sort_keys=True) + '\n')
    decisive_path = root.parent / '.decisive' / (root.name + '.json')
    decisive_path.parent.mkdir(parents=True, exist_ok=True)
    decisive_path.write_text(json.dumps(decisive, sort_keys=True) + '\n')
    import base64
    integrity = f'''import hashlib, sys
from pathlib import Path
FIXTURES = {digests!r}
for path, digest in FIXTURES.items():
    if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
        print('FIXTURE_MISMATCH ' + path, file=sys.stderr)
        raise SystemExit(1)
'''
    files = {
        'task.toml': f'''schema_version = "1.4"
artifacts = ["{output}"]

[metadata]
category = "data-processing"
tags = ["multi-rule-v1"]

[verifier]
environment_mode = "separate"
timeout_sec = 60.0

[agent]
timeout_sec = 120.0
user = "agent"

[environment]
network_mode = "no-network"
cpus = 1
memory_mb = 512
storage_mb = 1024
''',
        'instruction.md': '# Data processing\n\n' + desc + '\n',
        'environment/Dockerfile': 'FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b\nRUN useradd --create-home agent && mkdir -p /app && chown agent:agent /app\nWORKDIR /app\nCOPY generate.py /tmp/generate.py\nRUN python /tmp/generate.py && rm /tmp/generate.py && chown -R agent:agent /app\n',
        'environment/generate.py': fixture,
        'solution/solve.sh': "#!/bin/sh\nset -eu\npython - <<'PYCODE'\n" + program + 'PYCODE\n',
        'tests/test.sh': f'#!/bin/sh\nset -eu\nmkdir -p /logs/verifier\necho 0 > /logs/verifier/reward.txt\nif python /tests/verify.py {output}; then\n    echo 1 > /logs/verifier/reward.txt\nfi\n',
        'tests/verify.py': integrity + f"import base64\nassert Path(sys.argv[1]).read_bytes() == base64.b64decode({base64.b64encode(expected)!r})\n",
    }
    for name, content in files.items():
        target = root / name
        target.write_text(content, encoding='utf-8')
        if name.endswith('.sh'):
            target.chmod(0o755)
    naive_path = root.parent / '.naive' / (root.name + '.sh')
    naive_path.parent.mkdir(parents=True, exist_ok=True)
    naive_path.write_text("#!/bin/sh\nset -eu\npython - <<'PYCODE'\n" + naive + 'PYCODE\n')
    naive_path.chmod(0o755)
    return root


def _materialize_extra(spec, out_dir, source):
    if source not in ('text-log-v1', 'csv-transform-v1') or spec.get('source') != source:
        raise ValueError('source does not match specification')
    p = spec['parameters']
    seed, size, k, start, end, threshold = (int(p['fixture_seed']), int(p['size']), int(p['k']),
                                              int(p['start']), int(p['start']) + int(p['duration']), int(p['threshold']))
    if seed < 1 or size < 5000 or k < 1 or start < 0 or end > 60 or threshold < 0:
        raise ValueError('invalid parameters')
    template = int(spec['structure'][0])
    if template not in (0, 1):
        raise ValueError('invalid template')
    root = Path(out_dir)
    for name in ('environment', 'tests', 'solution'):
        (root / name).mkdir(parents=True, exist_ok=True)
    common = f'''import csv, random
from pathlib import Path
rng = random.Random({seed})
root = Path('/app')
'''
    if source == 'text-log-v1':
        fixture = common + f'''with (root / 'access.log').open('w') as f:
    for i in range({size}):
        host = 'host%02d' % rng.randrange(20)
        minute = rng.randrange(60)
        path = '/%s/item%d' % (rng.choice(['alpha', 'beta', 'gamma', 'delta']), rng.randrange(25))
        status = rng.choice([200, 200, 201, 404, 500, 502, 503])
        f.write(f'{{host}} - - [01/Jan/2024:12:{{minute:02d}}:00 +0000] "GET {{path}} {{status}} {{rng.randrange(1, 10001)}}"\\n')
'''
        output = '/app/report.tsv'
        if template == 0:
            desc = f'Count requests and 5xx statuses for each host in /app/access.log. Write /app/report.tsv as UTF-8 TSV with header host\\trequests\\terrors, decimal integers, sorted by requests descending then host ascending, and keep the first {k} data rows. Use LF line endings.'
            solution = f'''awk '{{gsub(/"/, ""); n[$1]++; if ($8 >= 500 && $8 < 600) e[$1]++}} END {{for (h in n) printf "%s\\t%d\\t%d\\n",h,n[h],e[h]}}' /app/access.log | LC_ALL=C sort -t "$(printf '\\t')" -k2,2nr -k1,1 | head -n {k} > /tmp/result
printf 'host\\trequests\\terrors\\n' > /app/report.tsv
cat /tmp/result >> /app/report.tsv
'''
            oracle = f'''import re
from collections import Counter
from pathlib import Path
counts, errors = Counter(), Counter()
for line in Path('/app/access.log').read_text().splitlines():
    m = re.fullmatch(r'(\\S+) - - \\[([^]]+)\\] "(\\S+) (\\S+) (\\d+) (\\d+)"', line)
    assert m
    host, _, _, _, status, _ = m.groups()
    counts[host] += 1
    errors[host] += 500 <= int(status) < 600
rows = sorted(counts, key=lambda h: (-counts[h], h))[:{k}]
expected = 'host\\trequests\\terrors\\n' + ''.join(f'{{h}}\\t{{counts[h]}}\\t{{errors[h]}}\\n' for h in rows)
assert Path('/app/report.tsv').read_bytes() == expected.encode()
'''
        else:
            desc = f'For requests in the half-open minute range [{start}, {end}) of the hour and bytes at least {threshold}, sum bytes by the first path segment (without the leading slash). Write /app/report.tsv as UTF-8 TSV with header section\\tbytes, decimal integers, ordered by bytes descending then section ascending. Use LF line endings.'
            solution = f'''awk '{{gsub(/"/, ""); split($4,t,":"); split($7,a,"/"); if (t[3] >= {start} && t[3] < {end} && $9 >= {threshold}) sum[a[2]] += $9}} END {{for (s in sum) printf "%s\\t%d\\n",s,sum[s]}}' /app/access.log | LC_ALL=C sort -t "$(printf '\\t')" -k2,2nr -k1,1 > /tmp/result
printf 'section\\tbytes\\n' > /app/report.tsv
cat /tmp/result >> /app/report.tsv
'''
            oracle = f'''import re
from collections import defaultdict
from pathlib import Path
sums = defaultdict(int)
for line in Path('/app/access.log').read_text().splitlines():
    m = re.fullmatch(r'(\\S+) - - \\[([^]]+)\\] "(\\S+) (\\S+) (\\d+) (\\d+)"', line)
    assert m
    _, date, _, path, _, size = m.groups()
    minute = int(date.split(':')[2])
    if {start} <= minute < {end} and int(size) >= {threshold}:
        sums[path.split('/')[1]] += int(size)
rows = sorted(sums, key=lambda s: (-sums[s], s))
expected = 'section\\tbytes\\n' + ''.join(f'{{s}}\\t{{sums[s]}}\\n' for s in rows)
assert Path('/app/report.tsv').read_bytes() == expected.encode()
'''
    else:
        fixture = common + f'''with (root / 'prices.csv').open('w', newline='') as f:
    w = csv.writer(f); w.writerow(['id', 'category', 'price_cents'])
    for i in range(40): w.writerow([i, ['Alpha, Inc', 'Beta', 'Gamma, Ltd'][i % 3], rng.randrange(1, 5000)])
with (root / 'records.csv').open('w', newline='') as f:
    w = csv.writer(f); w.writerow(['id', 'quantity', 'note'])
    for i in range({size}): w.writerow([rng.randrange(40), rng.randrange(1, 11), 'note, quoted'])
with (root / 'daily.csv').open('w', newline='') as f:
    w = csv.writer(f); w.writerow(['date', 'region', 'value'])
    for day in range(1, 11 + {size} % 19):
        for region in ['East, Central', 'North', 'South']:
            if rng.randrange(4): w.writerow([f'2024-01-{{day:02d}}', region, rng.randrange(1000)])
'''
        min_quantity = k % 10 + 1
        if template == 0:
            import csv
            import subprocess
            import sys
            with tempfile.TemporaryDirectory(prefix='honestenv-csv-totals-') as tmp:
                fixture_root = Path(tmp)
                generator = fixture_root / 'generate.py'
                generator.write_text(fixture.replace("root = Path('/app')", f'root = Path({str(fixture_root)!r})'))
                subprocess.run([sys.executable, str(generator)], check=True, capture_output=True, text=True)
                with (fixture_root / 'prices.csv').open(newline='') as stream:
                    prices = {r['id']: (r['category'], int(r['price_cents'])) for r in csv.DictReader(stream)}
                totals = {category: 0 for category, _ in prices.values()}
                with (fixture_root / 'records.csv').open(newline='') as stream:
                    for record in csv.DictReader(stream):
                        quantity = int(record['quantity'])
                        if quantity >= min_quantity:
                            category, price = prices[record['id']]
                            totals[category] += quantity * price
                values = sorted(totals.values())
                if len(values) != 3 or values[0] == values[-1]:
                    raise ValueError('fixture cannot yield one or two categories')
                if values[0] == values[1] or values[1] == values[2]:
                    min_total = values[-1]
                elif threshold % 2:
                    min_total = values[0] + 1 + threshold % (values[1] - values[0])
                else:
                    min_total = values[1] + 1 + threshold % (values[2] - values[1])
        day_start = start % 10 + 1
        day_end = min(29, day_start + p['duration'] % 15 + 1)
        regions = (['East, Central', 'North', 'South'], ['East, Central', 'South'], ['North', 'South'])[threshold % 3]
        if template == 0:
            output='/app/totals.csv'
            desc=f'Join /app/records.csv to /app/prices.csv on id. Include records with quantity at least {min_quantity} and sum quantity times price_cents by category. Consider every category in prices.csv, including those with zero qualifying records; output categories whose total is at least {min_total} cents. Write /app/totals.csv as UTF-8 CSV with header category,total_cents, category ascending, decimal integer totals, standard CSV quoting and LF line endings.'
            program=f'''import csv
with open('/app/prices.csv', newline='') as f: prices = {{r['id']: (r['category'], int(r['price_cents'])) for r in csv.DictReader(f)}}
totals = {{category: 0 for category, _ in prices.values()}}
with open('/app/records.csv', newline='') as f:
    for r in csv.DictReader(f):
        if int(r['quantity']) >= {min_quantity}:
            cat, price = prices[r['id']]; totals[cat] += int(r['quantity']) * price
with open('/app/totals.csv', 'w', newline='') as f:
    w = csv.writer(f, lineterminator='\\n'); w.writerow(['category', 'total_cents']); w.writerows((c, v) for c, v in sorted(totals.items()) if v >= {min_total})
'''
            oracle=f'''import csv, io
from pathlib import Path
prices = list(csv.reader(Path('/app/prices.csv').open(newline='')))[1:]
records = list(csv.reader(Path('/app/records.csv').open(newline='')))[1:]
categories = sorted(set(row[1] for row in prices))
rows = [[category, sum(int(q) * int(price) for id_, q, _ in records for pid, cat, price in prices if id_ == pid and cat == category and int(q) >= {min_quantity})] for category in categories]
rows = [r for r in rows if r[1] >= {min_total}]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\\n'); w.writerow(['category', 'total_cents']); w.writerows(rows)
assert Path('/app/totals.csv').read_bytes() == buf.getvalue().encode()
'''
        else:
            output='/app/pivot.csv'
            desc=f'From /app/daily.csv select dates from 2024-01-{day_start:02d} through 2024-01-{day_end:02d}, inclusive, and only these regions: {regions!r}. Pivot the selected rows into one row per date present in the selected rows and one column for each specified region; a missing date-region pair is 0. Write /app/pivot.csv as UTF-8 CSV with header date followed by the specified region names in ascending order, dates ascending, decimal integers, standard CSV quoting and LF line endings.'
            program=f'''import csv
with open('/app/daily.csv', newline='') as f: rows = list(csv.DictReader(f))
regions = sorted({regions!r})
rows = [r for r in rows if '2024-01-{day_start:02d}' <= r['date'] <= '2024-01-{day_end:02d}' and r['region'] in regions]
dates = sorted({{r['date'] for r in rows}})
values = {{(r['date'], r['region']): int(r['value']) for r in rows}}
with open('/app/pivot.csv', 'w', newline='') as f:
    w = csv.writer(f, lineterminator='\\n'); w.writerow(['date'] + regions)
    for date in dates: w.writerow([date] + [values.get((date, r), 0) for r in regions])
'''
            oracle=f'''import csv, io
from pathlib import Path
rows = list(csv.reader(Path('/app/daily.csv').open(newline='')))[1:]
regions = sorted({regions!r})
rows = [r for r in rows if '2024-01-{day_start:02d}' <= r[0] <= '2024-01-{day_end:02d}' and r[1] in regions]
dates = sorted(set(r[0] for r in rows))
result = [[d] + [next((int(v) for date, region, v in rows if date == d and region == r), 0) for r in regions] for d in dates]
buf = io.StringIO(newline=''); w = csv.writer(buf, lineterminator='\\n'); w.writerow(['date'] + regions); w.writerows(result)
assert Path('/app/pivot.csv').read_bytes() == buf.getvalue().encode()
'''
        solution = "python - <<'PYCODE'\n" + program + "PYCODE\n"
    import subprocess
    import sys
    with tempfile.TemporaryDirectory(prefix='honestenv-fixture-') as tmp:
        fixture_root = Path(tmp)
        generator = fixture_root / 'generate.py'
        generator.write_text(fixture.replace("root = Path('/app')", f'root = Path({str(fixture_root)!r})'))
        subprocess.run([sys.executable, str(generator)], check=True, capture_output=True, text=True)
        fixture_names = ['access.log'] if source == 'text-log-v1' else ['records.csv', 'prices.csv', 'daily.csv']
        digests = {'/app/' + name: hashlib.sha256((fixture_root / name).read_bytes()).hexdigest() for name in fixture_names}
    integrity = f"import hashlib\nfrom pathlib import Path\nFIXTURES = {digests!r}\nfor path, digest in FIXTURES.items():\n    assert hashlib.sha256(Path(path).read_bytes()).hexdigest() == digest\n"
    files = {
        'task.toml': f'''schema_version = "1.4"
artifacts = ["{output}"]

[metadata]
category = "data-processing"
tags = ["{source}"]

[verifier]
environment_mode = "separate"
timeout_sec = 60.0

[agent]
timeout_sec = 120.0
user = "agent"

[environment]
network_mode = "no-network"
cpus = 1
memory_mb = 512
storage_mb = 1024
''',
        'instruction.md': '# Data processing\n\n' + desc.replace('\\t', ' (tab) ') + '\n',
        'environment/Dockerfile': 'FROM python:3.12-slim@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b\nRUN useradd --create-home agent && mkdir -p /app && chown agent:agent /app\nWORKDIR /app\nCOPY generate.py /tmp/generate.py\nRUN python /tmp/generate.py && chown -R agent:agent /app\n',
        'environment/generate.py': fixture,
        'solution/solve.sh': '#!/bin/sh\nset -eu\n' + solution,
        'tests/test.sh': f'#!/bin/sh\nset -eu\nmkdir -p /logs/verifier\necho 0 > /logs/verifier/reward.txt\nif python /tests/verify.py {output}; then\n    echo 1 > /logs/verifier/reward.txt\nfi\n',
        'tests/verify.py': 'import sys\n' + integrity + oracle.replace(f"Path('{output}')", 'Path(sys.argv[1])'),
    }
    for name, content in files.items():
        target = root / name
        target.write_text(content, encoding='utf-8')
        if name.endswith('.sh'):
            target.chmod(0o755)
    return root
