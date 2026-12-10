import json
import tempfile
import unittest
from unittest.mock import patch

import honestenv.factory as factory
from honestenv.factory import generate, run


class FactoryTests(unittest.TestCase):
    def test_reproducible_resume_and_splits(self):
        with tempfile.TemporaryDirectory() as directory:
            path = factory.Path(directory) / 'checkpoint.json'
            self.assertEqual(list(generate(42, 100)), list(generate(42, 100)))
            result = run(42, 100, path)
            self.assertEqual(result, run(42, 100, path))
            self.assertEqual(result['counts']['generated'], 100)
            self.assertEqual(result['counts']['accepted'] + result['counts']['excluded'], 100)
            self.assertEqual(len({x['structure'] for x in result['accepted']}), len(result['accepted']))
            self.assertTrue(all(x['quality'] == 'pending_manual_review' for x in result['accepted']))
            groups = {}
            for item in result['accepted']:
                groups.setdefault(item['family_id'], []).append(item['split'])
            self.assertTrue(any(len(splits) > 1 for splits in groups.values()))
            self.assertTrue(all(len(set(splits)) == 1 for splits in groups.values()))
            with self.assertRaisesRegex(ValueError, 'configuration'):
                run(43, 100, path)
            self.assertEqual(json.loads(path.read_text()), result)

    def test_empty(self):
        with tempfile.TemporaryDirectory() as directory:
            path = factory.Path(directory) / 'empty.json'
            with patch('honestenv.factory.os.replace', wraps=factory.os.replace) as replace:
                self.assertEqual(run(1, 0, path)['counts']['generated'], 0)
                replace.assert_called_once()

    def test_interrupted_checkpoint_resumes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = factory.Path(directory)
            baseline = run(7, 30, root / 'baseline.json')
            real_replace = factory.os.replace
            writes = 0

            def interrupted(source, destination):
                nonlocal writes
                writes += 1
                if writes == 8:
                    raise OSError('simulated interruption')
                real_replace(source, destination)

            checkpoint = root / 'resume.json'
            with patch('honestenv.factory.os.replace', side_effect=interrupted):
                with self.assertRaisesRegex(OSError, 'interruption'):
                    run(7, 30, checkpoint)
            self.assertTrue((root / 'resume.json.tmp').exists())
            self.assertEqual(run(7, 30, checkpoint), baseline)
            self.assertFalse((root / 'resume.json.tmp').exists())

    def test_corrupted_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            path = factory.Path(directory) / 'checkpoint.json'
            path.write_text('{')
            with self.assertRaisesRegex(ValueError, 'corrupted'):
                run(1, 1, path)

    def test_duplicate_content(self):
        candidates = [
            {'id': '1', 'family_id': 'a', 'structure': 'one', 'parameters': {'x': 1}},
            {'id': '2', 'family_id': 'a', 'structure': 'two', 'parameters': {'x': 1}},
        ]
        with tempfile.TemporaryDirectory() as directory, patch('honestenv.factory.generate', return_value=iter(candidates)):
            result = run(1, 2, factory.Path(directory) / 'checkpoint.json')
        self.assertEqual(result['excluded'], [{'id': '2', 'reason': 'duplicate_content'}])

    def test_stale_temporary_checkpoint_removed_on_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            path = factory.Path(directory) / 'checkpoint.json'
            run(1, 0, path)
            stale = factory.Path(str(path) + '.tmp')
            stale.write_text('stale')
            run(1, 0, path)
            self.assertFalse(stale.exists())


class FunnelTests(unittest.TestCase):
    def test_lineage_splits_and_exposure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = factory.Path(directory)
            specs = list(generate(17, 50))
            state = {'config': {'seed': 17, 'count': 50}, 'items': [
                {'spec': spec, 'reason': None, 'stages': {'split': {'passed': True,
                 'data': {'split': 'eval' if int(factory._hash([17, spec['family_id']])[:16], 16) / 2**64 < .2 else 'train'}}}}
                for spec in specs]}
            factory.write_lineage(state, root)
            self.assertTrue(factory.lineage_check(root)['ok'])
            result = factory.record_exposure(root, split='eval', actor='test', note='review')
            self.assertIn('warning', result)
            self.assertEqual(len(json.loads((root / 'lineage.json').read_text())['exposure_log']), 1)
            data = json.loads((root / 'lineage.json').read_text())
            data['tasks'][0]['family_id'] = data['tasks'][-1]['family_id']
            data['tasks'][0]['split'] = 'eval'
            data['tasks'][-1]['split'] = 'train'
            (root / 'lineage.json').write_text(json.dumps(data))
            self.assertFalse(factory.lineage_check(root)['ok'])

    def test_record_exposure_rejects_blank_actor_and_note(self):
        with tempfile.TemporaryDirectory() as directory:
            root = factory.Path(directory)
            factory.write_lineage({'config': {'seed': 0, 'count': 0}, 'items': []}, root)
            path = root / 'lineage.json'
            before = path.read_bytes()
            for actor, note in (('', 'review'), (' ', 'review'), ('test', ''), ('test', ' ')):
                with self.subTest(actor=actor, note=note):
                    with self.assertRaisesRegex(ValueError, '^actor and note must be non-empty strings$'):
                        factory.record_exposure(root, split='train', actor=actor, note=note)
                    self.assertEqual(path.read_bytes(), before)

    def test_materialize_deterministic_and_static(self):
        from honestenv.cli import check_task
        with tempfile.TemporaryDirectory() as directory:
            root = factory.Path(directory)
            spec = next(generate(7, 12))
            a = factory.materialize(spec, root / 'a')
            b = factory.materialize(spec, root / 'b')
            self.assertEqual({str(p.relative_to(a)): p.read_bytes() for p in a.rglob('*') if p.is_file()},
                             {str(p.relative_to(b)): p.read_bytes() for p in b.rglob('*') if p.is_file()})
            self.assertTrue(check_task(a, static_only=True).passed)

    def test_sql_order_mutation_rejected_for_generated_tasks(self):
        from honestenv.mutations import mutations
        from honestenv.package import load

        top_k_count = 0
        with tempfile.TemporaryDirectory() as directory:
            for spec in generate(17, 50):
                with self.subTest(task=spec['id']):
                    root = factory.materialize(spec, factory.Path(directory) / spec['id'])
                    solution = (root / 'solution/solve.sh').read_text()
                    cases = {c.name: c for c in mutations(load(root))}
                    verifier = (root / 'tests/verify.py').read_text().replace(
                        "query = Path('/app/query.sql').read_text()", 'query = QUERY')
                    def verify(script):
                        query = script.split("<<'SQL'\n", 1)[1].split('\nSQL', 1)[0]
                        exec(verifier, {'QUERY': query})
                    verify(solution)
                    names = ['mutation:drop-order-by']
                    if spec['structure'].startswith('1-'):
                        top_k_count += 1
                        names.append('mutation:drop-having')
                    for name in names:
                        with self.subTest(mutation=name):
                            with self.assertRaises(AssertionError):
                                verify(cases[name].setup.text)
        self.assertGreater(top_k_count, 0)

    def test_funnel_counts_and_resume(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            root = factory.Path(directory)
            result = {'oracle': {'status': 'checked', 'reward': 1, 'rewards': [1, 1], 'test_rcs': [0, 0], 'evidence': 'solve rc=0;'},
                      'nop': {'status': 'checked', 'reward': 0, 'rewards': [0, 0], 'test_rcs': [0, 0], 'evidence': 'solve rc=0;'}}
            result['tests-precreate'] = dict(result['nop'])
            candidates = list(generate(7, 3))
            candidates[1]['parameters'] = candidates[0]['parameters']
            checkpoint = root / 'checkpoint'
            with patch('honestenv.factory.generate', side_effect=lambda *_: iter(candidates)), \
                 patch('honestenv.cli.check_task', return_value=SimpleNamespace(passed=True)), \
                 patch('honestenv.factory._docker_gates', return_value=result) as docker:
                real = factory.os.replace
                calls = 0
                def interrupt(src, dst):
                    nonlocal calls
                    calls += 1
                    if calls == 5:
                        raise OSError('interrupt')
                    real(src, dst)
                with patch('honestenv.factory.os.replace', side_effect=interrupt):
                    with self.assertRaisesRegex(OSError, 'interrupt'):
                        factory.funnel(7, 3, root / 'tasks', checkpoint)
                state = factory.funnel(7, 3, root / 'tasks', checkpoint)
                self.assertEqual(state['stages']['deduplicate']['excluded'], {'duplicate_content': 1})
                self.assertEqual(state['stages']['split']['passed'], 2)
                self.assertEqual(docker.call_count, 2)
                self.assertEqual(factory.funnel(7, 3, root / 'tasks', checkpoint), state)
