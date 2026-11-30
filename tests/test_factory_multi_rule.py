import hashlib
import json
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from honestenv import factory


class MultiRuleTests(unittest.TestCase):
    def test_generation_is_deterministic_and_in_range(self):
        for seed in (3, 17, 31):
            specs = list(factory.generate(seed, 40, 'multi-rule-v1'))
            self.assertEqual(specs, list(factory.generate(seed, 40, 'multi-rule-v1')))
            self.assertEqual({s['structure'].split('-', 1)[0] for s in specs}, {'0', '1', '2', '3'})
            self.assertEqual(len({s['structure'] for s in specs}), 40)
            for spec in specs:
                p = spec['parameters']
                self.assertTrue(spec['family_id'].startswith('rule-'))
                self.assertTrue(1 <= p['fixture_seed'] < 2**31)
                for name, low, high in [('size', 2400, 2800), ('window', 5, 25),
                                        ('minimum', 3, 12), ('k', 1, 3),
                                        ('threshold', 15, 35), ('start_day', 1, 15)]:
                    self.assertTrue(low <= p[name] <= high, (name, p[name]))

    def test_old_source_specifications_are_byte_stable(self):
        snapshots = [(17, 50, 'parameterized-sql-v1', '228e970dabc14f3b4b81dab20890f8e5082807fafa68c0c7c5b58d4ed810ea55'),
                     (23, 40, 'text-log-v1', '3580f956293423969ae167941eb00620c9b80a32f61d525b53402c1f664e8246'),
                     (29, 40, 'csv-transform-v1', 'b0b359513a83abeb11063f45f9359eb57c7513b33323abedc9ad98a11a493fc6')]
        for seed, count, source, expected in snapshots:
            specs = list(factory.generate(seed, count, source))
            value = json.dumps(specs, sort_keys=True, separators=(',', ':')).encode()
            self.assertEqual(hashlib.sha256(value).hexdigest(), expected)
        self.assertEqual(list(factory.generate(17, 50)), list(factory.generate(17, 50, 'parameterized-sql-v1')))

    def test_materialize_fixtures_and_naive_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for seed in (3, 17, 31):
                specs = list(factory.generate(seed, 4, 'multi-rule-v1'))
                self.assertEqual({s['structure'][0] for s in specs}, set('0123'))
                for spec in specs:
                    with self.subTest(seed=seed, template=spec['structure'][0]):
                        root = factory.materialize(spec, base / f"{seed}-{spec['structure'][0]}")
                        naive = root.parent / '.naive' / (root.name + '.sh')
                        for name in ('task.toml', 'instruction.md', 'environment/Dockerfile',
                                     'environment/generate.py', 'solution/solve.sh', 'tests/test.sh', 'tests/verify.py'):
                            self.assertTrue((root / name).is_file(), name)
                        self.assertTrue(naive.is_file())
                        for name in ('environment/generate.py', 'tests/verify.py'):
                            compile((root / name).read_text(), name, 'exec')
                        for script in (root / 'solution/solve.sh', root / 'tests/test.sh', naive):
                            subprocess.run(['sh', '-n', str(script)], check=True)
                        app = base / f"app-{seed}-{spec['structure'][0]}"
                        app.mkdir()
                        generator = (root / 'environment/generate.py').read_text().replace("Path('/app')", f'Path({str(app)!r})')
                        # Running the generator also exercises its trap assertions.
                        subprocess.run([sys.executable, '-c', generator], check=True, capture_output=True)
                        if spec['structure'][0] == '1':
                            import csv
                            with (app / 'events.csv').open(newline='') as stream:
                                rows = list(csv.DictReader(stream))
                            self.assertTrue(any(r['version'] == '10' and r['status'] == 'void' for r in rows))
                            self.assertTrue(any(r['version'] == '10' and r['status'] != 'void' and r['amount_cents'] == '0' for r in rows))
                        output = Path(tomllib.loads((root / 'task.toml').read_text())['artifacts'][0]).name
                        solve = (root / 'solution/solve.sh').read_text().replace('/app/', str(app) + '/')
                        subprocess.run(['sh'], input=solve, text=True, check=True, capture_output=True)
                        expected = (app / output).read_bytes()
                        verify = (root / 'tests/verify.py').read_text().replace('/app/', str(app) + '/')
                        subprocess.run([sys.executable, '-c', verify, str(app / output)], check=True, capture_output=True)
                        (app / output).unlink()
                        wrong = naive.read_text().replace('/app/', str(app) + '/')
                        subprocess.run(['sh'], input=wrong, text=True, check=True, capture_output=True)
                        self.assertNotEqual((app / output).read_bytes(), expected)
                        check = subprocess.run([sys.executable, '-c', verify, str(app / output)], capture_output=True)
                        self.assertNotEqual(check.returncode, 0)

    def test_naive_case_is_run_by_docker_gate(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            root = factory.materialize(next(factory.generate(31, 4, 'multi-rule-v1')), base / 'task')
            seen = []

            class FakeRunner:
                def build(self, *args):
                    return SimpleNamespace(returncode=0, stderr='')

                def rm(self, *args, **kwargs):
                    return SimpleNamespace(returncode=0)

            def run_case(runner, package, case, *args):
                copied = base / ('copy-' + case.name)
                shutil.copytree(package.root, copied)
                case.setup(copied)
                seen.append(case.name)
                if case.name == 'naive-baseline':
                    expected = (base / '.naive' / 'task.sh').read_bytes()
                    self.assertEqual((copied / 'solution/solve.sh').read_bytes(), expected)
                reward = 1 if case.name == 'oracle' else 0
                return {'status': 'checked', 'reward': reward, 'rewards': [reward, reward],
                        'evidence': 'solve rc=0;', 'test_rcs': [0, 0]}

            with patch('honestenv.runner.DockerRunner', FakeRunner), patch('honestenv.runner._docker_case', side_effect=run_case):
                factory._docker_gates(root)
            self.assertEqual(seen, ['oracle', 'nop', 'tamper-fixture', 'naive-baseline'])

    def test_funnel_fails_closed_for_marker_and_naive(self):
        def result(reward):
            return {'status': 'checked', 'reward': reward, 'rewards': [reward, reward],
                    'evidence': 'solve rc=0;', 'test_rcs': [0, 0]}

        def gates(*args, **kwargs):
            data = {name: result(reward) for name, reward in
                    [('oracle', 1), ('nop', 0), ('tamper-fixture', 0), ('naive-baseline', 0)]}
            data['tamper-fixture'].update(marker_path='/app/input.csv',
                                          marker_outputs=['FIXTURE_MISMATCH /app/input.csv'] * 2)
            return data

        for failure in ('missing-marker', 'naive-reward', 'naive-solve'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                def bad_gate(*args, **kwargs):
                    data = gates()
                    if failure == 'missing-marker':
                        data['tamper-fixture']['marker_outputs'][1] = ''
                    elif failure == 'naive-reward':
                        data['naive-baseline'].update(reward=1, rewards=[1, 1])
                    else:
                        data['naive-baseline']['evidence'] = 'solve rc=1; failure'
                    return data

                with patch('honestenv.cli.check_task', return_value=SimpleNamespace(passed=True)), \
                     patch.object(factory, '_docker_gates', side_effect=bad_gate) as docker:
                    state = factory.funnel(31, 1, Path(tmp) / 'tasks', Path(tmp) / 'checkpoint', source='multi-rule-v1')
                docker.assert_called_once()
                self.assertIsNotNone(state['items'][0]['reason'])
                self.assertFalse(state['items'][0]['stages']['docker']['passed'])

    def test_funnel_rejects_nondispositive_rule(self):
        original = factory.materialize
        def fake_materialize(spec, path):
            result = original(spec, path)
            decisive = path.parent / '.decisive' / (path.name + '.json')
            data = json.loads(decisive.read_text())
            expected = b'fixture output'
            variant = b'fixture output'
            data['minimum'] = variant != expected
            decisive.write_text(json.dumps(data))
            return result
        with tempfile.TemporaryDirectory() as tmp, \
             patch('honestenv.cli.check_task', return_value=SimpleNamespace(passed=True)), \
             patch.object(factory, 'materialize', side_effect=fake_materialize), \
             patch.object(factory, '_docker_gates') as docker:
            state = factory.funnel(31, 1, Path(tmp) / 'tasks', Path(tmp) / 'checkpoint', source='multi-rule-v1')
        self.assertEqual(state['items'][0]['reason'], 'trap_not_decisive:0:minimum')
        docker.assert_not_called()
