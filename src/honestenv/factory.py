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
        cases = [oracle, NopCase()]
        verifier = (package.root / 'tests/verify.py').read_text()
        if 'FIXTURES = ' in verifier:
            import ast
            tree = ast.parse(verifier)
            fixtures = next(ast.literal_eval(node.value) for node in tree.body
                            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'FIXTURES' for t in node.targets))
            def tamper(copy):
                solve = copy / 'solution/solve.sh'
                original = solve.read_text()
                commands = ''.join(f"head -n 1 {path} > /tmp/fixture-first && cat /tmp/fixture-first > {path}\n" for path in fixtures)
                solve.write_text('#!/bin/sh\nset -eu\n' + commands + original)
            cases.append(Case('tamper-fixture', 'baseline', 'must-reject', 'fixture integrity', tamper))
        for case in cases:
            result[case.name] = _docker_case(runner, package, case, tag, timeout, 2, time.monotonic() + 600, 'none')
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
                elif stage == 'docker':
                    data = _docker_gates(root / spec['id'], keep_images=keep_images)
                    checks = [('oracle', 1), ('nop', 0)]
                    if source != 'parameterized-sql-v1':
                        checks.append(('tamper-fixture', 0))
                    for name, expected in checks:
                        result = data[name]
                        if (result['status'] != 'checked' or result['reward'] != expected
                                or not result['evidence'].startswith('solve rc=0;')
                                or any(rc != 0 for rc in result['test_rcs'])):
                            reason = ('docker_tamper_failed' if name == 'tamper-fixture' else f'docker_{name}_failed:{result["status"]}')
                            break
                elif stage == 'stability':
                    cases = ('oracle', 'nop') if source == 'parameterized-sql-v1' else ('oracle', 'nop', 'tamper-fixture')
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
    if not isinstance(actor, str) or not isinstance(note, str):
        raise ValueError('actor and note must be strings')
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
