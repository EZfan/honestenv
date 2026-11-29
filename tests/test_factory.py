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
