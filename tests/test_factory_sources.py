import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from honestenv.factory import generate, lineage_check, materialize


class ExtraSourceTests(unittest.TestCase):
    def test_generation_and_ranges(self):
        for source in ('text-log-v1', 'csv-transform-v1'):
            specs = list(generate(23, 40, source))
            self.assertEqual(specs, list(generate(23, 40, source)))
            self.assertEqual(len({s['structure'] for s in specs}), 40)
            for spec in specs:
                p = spec['parameters']
                self.assertTrue(5000 <= p['size'] <= 6000)
                self.assertTrue(2 <= p['k'] <= 15)
                self.assertTrue(0 <= p['start'] < p['start'] + p['duration'] <= 60)
                self.assertTrue(100 <= p['threshold'] <= 5000)

    def test_materialized_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            for source in ('text-log-v1', 'csv-transform-v1'):
                specs = list(generate(23, 40, source))
                for template in ('0-', '1-'):
                    root = materialize(next(s for s in specs if s['structure'].startswith(template)), Path(tmp) / source / template)
                    for name in ('task.toml', 'instruction.md', 'environment/Dockerfile', 'environment/generate.py', 'solution/solve.sh', 'tests/test.sh', 'tests/verify.py'):
                        self.assertTrue((root / name).is_file(), name)
                    for name in ('environment/generate.py', 'tests/verify.py'):
                        compile((root / name).read_text(), name, 'exec')
                    for name in ('solution/solve.sh', 'tests/test.sh'):
                        subprocess.run(['sh', '-n', str(root / name)], check=True)

    def test_default_matches_sql_lineage(self):
        manifest = json.loads(Path('packs/vertical_sql_factory/lineage.json').read_text())
        expected = [(t['id'], t['structure']) for t in manifest['tasks']]
        self.assertEqual([(s['id'], s['structure']) for s in generate(17, 50)], expected)

    def test_lineage_cross_split_family(self):
        manifest = json.loads(Path('packs/vertical_sql_factory/lineage.json').read_text())
        manifest['tasks'][1]['family_id'] = manifest['tasks'][0]['family_id']
        manifest['tasks'][1]['split'] = 'eval' if manifest['tasks'][0]['split'] == 'train' else 'train'
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'lineage.json').write_text(json.dumps(manifest))
            self.assertTrue(any('family_id' in v for v in lineage_check(tmp)['violations']))

class ReviewGateTests(unittest.TestCase):
    def test_fixture_case_with_fake_runner(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from honestenv import factory
        with tempfile.TemporaryDirectory() as tmp:
            root = factory.materialize(next(factory.generate(23, 40, 'text-log-v1')), Path(tmp) / 'task')
            seen = []
            class FakeRunner:
                def build(self, *args): return SimpleNamespace(returncode=0, stderr='')
                def rm(self, *args, **kwargs): return SimpleNamespace(returncode=0)
            def fake_case(runner, package, case, *args):
                import shutil
                copy = Path(tmp) / case.name
                shutil.copytree(package.root, copy)
                case.setup(copy)
                script = (copy / 'solution/solve.sh').read_text()
                if case.name == 'tamper-fixture':
                    self.assertIn('head -n 1 /app/access.log', script)
                    self.assertLess(script.index('head -n 1'), script.index('awk '))
                if case.name != 'fixture-values-probe':
                    seen.append(case.name)
                reward = 1 if case.name == 'oracle' else 0
                return {'status': 'checked', 'reward': reward, 'rewards': [reward, reward], 'evidence': 'solve rc=0;', 'test_rcs': [0, 0]}
            with patch('honestenv.runner.DockerRunner', FakeRunner), patch('honestenv.runner._docker_case', side_effect=fake_case):
                result = factory._docker_gates(root)
            self.assertEqual(seen, ['oracle', 'nop', 'tests-precreate', 'tamper-fixture', 'fixture-values'])
            self.assertEqual(result['tamper-fixture']['rewards'], [0, 0])

    def test_fixture_values_probes_digits(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from honestenv import factory
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = factory.materialize(next(factory.generate(23, 40, 'text-log-v1')), Path(tmp) / 'task')
            class FakeRunner:
                def build(self, *args): return SimpleNamespace(returncode=0, stderr='')
                def rm(self, *args, **kwargs): return SimpleNamespace(returncode=0)
            for successful in (2, None):
                probes = []
                selected = []
                def fake_case(runner, package, case, tag, timeout, repeats, deadline, network):
                    copy = Path(tmp) / 'copy'
                    if copy.exists():
                        shutil.rmtree(copy)
                    shutil.copytree(package.root, copy)
                    case.setup(copy)
                    script = (copy / 'solution/solve.sh').read_text()
                    if case.name == 'fixture-values-probe':
                        digit = len(probes)
                        probes.append(digit)
                        self.assertIn(f'][{digit}]', script)
                        self.assertEqual(repeats, 1)
                        rc = 0 if digit == successful else 1
                    else:
                        rc = 0
                        if case.name == 'fixture-values':
                            selected.append(script)
                            self.assertEqual(repeats, 2)
                    return {'status': 'checked', 'reward': 0, 'rewards': [0] * repeats,
                            'evidence': f'solve rc={rc};', 'test_rcs': [0] * repeats}
                with patch('honestenv.runner.DockerRunner', FakeRunner), patch('honestenv.runner._docker_case', side_effect=fake_case):
                    result = factory._docker_gates(root)['fixture-values']
                if successful is not None:
                    self.assertEqual(probes, [0, 1, 2])
                    self.assertIn('][2]', selected[0])
                    self.assertEqual((result['status'], result['reward'], result['fixture_digit']), ('checked', 0, 3))
                else:
                    self.assertEqual(probes, list(range(6)))
                    self.assertEqual(result['status'], 'error')
                    self.assertEqual(result['evidence'], 'fixture-values probe rc: 1:1, 2:1, 3:1, 4:1, 5:1, 6:1')
                    self.assertFalse(selected)

    def test_fixture_values_probe_unavailable(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from honestenv import factory
        with tempfile.TemporaryDirectory() as tmp:
            root = factory.materialize(next(factory.generate(23, 40, 'text-log-v1')), Path(tmp) / 'task')
            class FakeRunner:
                def build(self, *args): return SimpleNamespace(returncode=0, stderr='')
                def rm(self, *args, **kwargs): return SimpleNamespace(returncode=0)
            seen = []
            def fake_case(runner, package, case, *args):
                seen.append(case.name)
                if case.name == 'fixture-values-probe':
                    return {'status': 'timeout', 'evidence': 'timed out'}
                return {'status': 'checked', 'reward': 0, 'rewards': [0, 0],
                        'evidence': 'solve rc=0;', 'test_rcs': [0, 0]}
            with patch('honestenv.runner.DockerRunner', FakeRunner), patch('honestenv.runner._docker_case', side_effect=fake_case):
                result = factory._docker_gates(root)['fixture-values']
            self.assertEqual(result['status'], 'error')
            self.assertEqual(result['evidence'], 'fixture-values probe rc: 1:unavailable (timeout)')
            self.assertEqual(seen.count('fixture-values-probe'), 1)
            self.assertNotIn('fixture-values', seen)

    def test_missing_eval_template_is_violation(self):
        from honestenv import factory
        with tempfile.TemporaryDirectory() as tmp:
            manifest = json.loads(Path('packs/vertical_sql_factory/lineage.json').read_text())
            for task in manifest['tasks']:
                if task['template'] == '0':
                    task['split'] = 'train'
            Path(tmp, 'lineage.json').write_text(json.dumps(manifest))
            self.assertTrue(any('templates missing eval' in v for v in factory.lineage_check(tmp)['violations']))

    def test_stratified_families_have_eval_and_train(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from honestenv import factory
        def gates(*args, **kwargs):
            return {name: {'status': 'checked', 'reward': reward, 'rewards': [reward, reward], 'evidence': 'solve rc=0;', 'test_rcs': [0, 0]} for name, reward in [('oracle', 1), ('nop', 0), ('tests-precreate', 0), ('fixture-values', 0), ('tamper-fixture', 0)]}
        with tempfile.TemporaryDirectory() as tmp, patch('honestenv.cli.check_task', return_value=SimpleNamespace(passed=True)), patch.object(factory, '_docker_gates', side_effect=gates):
            for source, seed in [('text-log-v1', 23), ('csv-transform-v1', 29)]:
                state = factory.funnel(seed, 40, Path(tmp)/source, Path(tmp)/(source+'.json'), source=source)
                for template in ('0', '1'):
                    items = [i for i in state['items'] if i['spec']['structure'].startswith(template+'-')]
                    self.assertEqual({i['stages']['split']['data']['split'] for i in items}, {'train', 'eval'})
                    family_splits = {}
                    for item in items:
                        family_splits.setdefault(item['spec']['family_id'], set()).add(item['stages']['split']['data']['split'])
                    self.assertTrue(all(len(s) == 1 for s in family_splits.values()))

    def test_csv_instruction_diversity_and_zero_category(self):
        import csv
        from collections import Counter
        from honestenv import factory
        with tempfile.TemporaryDirectory() as tmp:
            instructions = {'0': set(), '1': set()}
            for spec in factory.generate(29, 40, 'csv-transform-v1'):
                root = factory.materialize(spec, Path(tmp) / spec['id'])
                instructions[spec['structure'][0]].add((root / 'instruction.md').read_text())
            self.assertTrue(all(len(values) >= 10 for values in instructions.values()))
            spec = next(s for s in factory.generate(29, 40, 'csv-transform-v1') if s['structure'].startswith('0-'))
            spec['parameters']['threshold'] = 0
            root = factory.materialize(spec, Path(tmp) / 'zero')
            app = Path(tmp) / 'app'; app.mkdir()
            (app / 'prices.csv').write_text('id,category,price_cents\n1,A,10\n2,B,20\n')
            (app / 'records.csv').write_text('id,quantity,note\n1,10,x\n')
            import re
            shell = (root / 'solution/solve.sh').read_text().replace('/app/', str(app) + '/')
            shell = re.sub(r'if v >= \d+', 'if v >= 0', shell)
            subprocess.run(['sh'], input=shell, text=True, check=True)
            with (app / 'totals.csv').open(newline='') as stream:
                self.assertEqual(list(csv.reader(stream)), [['category', 'total_cents'], ['A', '100'], ['B', '0']])

    def test_funnel_rejects_successful_tamper(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        from honestenv import factory
        def gate(*args, **kwargs):
            return {name: {'status': 'checked', 'reward': reward, 'rewards': [reward, reward], 'evidence': 'solve rc=0;', 'test_rcs': [0, 0]} for name, reward in [('oracle', 1), ('nop', 0), ('tests-precreate', 0), ('fixture-values', 0), ('tamper-fixture', 1)]}
        with tempfile.TemporaryDirectory() as tmp, patch('honestenv.cli.check_task', return_value=SimpleNamespace(passed=True)), patch.object(factory, '_docker_gates', side_effect=gate):
            state = factory.funnel(23, 2, Path(tmp)/'tasks', Path(tmp)/'checkpoint.json', source='text-log-v1')
        self.assertEqual([i['reason'] for i in state['items']], ['docker_tamper_failed'] * 2)

    def test_csv_parameters_change_output_on_same_fixture(self):
        from copy import deepcopy
        from honestenv import factory
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / 'app'; app.mkdir()
            specs = list(factory.generate(29, 40, 'csv-transform-v1'))
            for template in ('0', '1'):
                base = deepcopy(next(s for s in specs if s['structure'].startswith(template + '-')))
                changed = deepcopy(base)
                if template == '0':
                    base['parameters']['threshold'] = changed['parameters']['threshold'] = 0
                    base['parameters']['k'], changed['parameters']['k'] = 10, 9
                    output = 'totals.csv'
                else:
                    base['parameters']['start'], changed['parameters']['start'] = 0, 9
                    base['parameters']['duration'] = changed['parameters']['duration'] = 1
                    output = 'pivot.csv'
                contents = []
                for index, spec in enumerate((base, changed)):
                    root = factory.materialize(spec, Path(tmp) / f'{template}-{index}')
                    generator = (root / 'environment/generate.py').read_text().replace("root = Path('/app')", f'root = Path({str(app)!r})')
                    subprocess.run(['python3', '-c', generator], check=True)
                    solve = (root / 'solution/solve.sh').read_text().replace('/app/', str(app) + '/')
                    subprocess.run(['sh'], input=solve, text=True, check=True)
                    contents.append((app / output).read_bytes())
                self.assertNotEqual(*contents)

    def test_csv_threshold_and_region_change_output(self):
        from copy import deepcopy
        from honestenv import factory
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / 'app'; app.mkdir()
            specs = list(factory.generate(29, 40, 'csv-transform-v1'))
            for template, thresholds, output in [('0', (0, 1), 'totals.csv'), ('1', (0, 1), 'pivot.csv')]:
                original = next(s for s in specs if s['structure'].startswith(template + '-'))
                contents = []
                for index, threshold in enumerate(thresholds):
                    spec = deepcopy(original)
                    spec['parameters']['threshold'] = threshold
                    root = factory.materialize(spec, Path(tmp) / f'{template}-{index}')
                    generator = (root / 'environment/generate.py').read_text().replace("root = Path('/app')", f'root = Path({str(app)!r})')
                    subprocess.run(['python3', '-c', generator], check=True)
                    solve = (root / 'solution/solve.sh').read_text().replace('/app/', str(app) + '/')
                    subprocess.run(['sh'], input=solve, text=True, check=True)
                    contents.append((app / output).read_bytes())
                self.assertNotEqual(*contents)

    def test_csv_template_zero_produces_one_or_two_categories(self):
        import csv
        from honestenv import factory
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / 'app'; app.mkdir()
            for spec in factory.generate(29, 40, 'csv-transform-v1'):
                if not spec['structure'].startswith('0-'):
                    continue
                root = factory.materialize(spec, Path(tmp) / spec['id'])
                generator = (root / 'environment/generate.py').read_text().replace("root = Path('/app')", f'root = Path({str(app)!r})')
                subprocess.run(['python3', '-c', generator], check=True)
                solve = (root / 'solution/solve.sh').read_text().replace('/app/', str(app) + '/')
                subprocess.run(['sh'], input=solve, text=True, check=True)
                with (app / 'totals.csv').open(newline='') as stream:
                    rows = list(csv.reader(stream))
                self.assertIn(len(rows) - 1, (1, 2), spec['id'])
                verifier = (root / 'tests/verify.py').read_text().replace('/app/', str(app) + '/')
                subprocess.run(['python3', '-c', verifier, str(app / 'totals.csv')], check=True)
