import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from honestenv.freeze import freeze, verify, retract, digest_json, task_digest
from honestenv.profile import quality_profile
import test_trials


class FreezeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'pack'
        self.root.mkdir()
        self.task('one')

    def task(self, name):
        task = self.root / name
        task.mkdir()
        (task / 'task.toml').write_text('task')
        (task / 'instruction.md').write_text('original')

    def test_lifecycle(self):
        self.assertEqual(freeze(self.root, '1', '2026-01-01'), 'frozen')
        self.assertEqual(verify(self.root), (True, [], []))
        before = (self.root / 'FREEZE.json').read_bytes()
        self.assertEqual(freeze(self.root, '1', '2026-01-02'), 'unchanged')
        self.assertEqual(before, (self.root / 'FREEZE.json').read_bytes())
        (self.root / 'one/instruction.md').write_text('changed')
        self.task('two')
        ok, problems, _ = verify(self.root)
        self.assertFalse(ok)
        self.assertIn('added: two', problems)
        self.assertTrue(any('changed: one' in p and 'instruction.md' in p for p in problems))
        with self.assertRaisesRegex(ValueError, 'one'):
            freeze(self.root, '1', '2026-01-02')
        self.assertEqual(freeze(self.root, '2', '2026-01-02', revise=True, reason='correction'), 'revised')
        data = json.loads((self.root / 'FREEZE.json').read_text())
        self.assertEqual(data['revisions'][0]['changed'], ['one', 'two'])
        retract(self.root, 'one', 'defect', '2026-01-03')
        self.assertEqual(verify(self.root)[2][0]['id'], 'one')
        self.assertTrue(verify(self.root)[0])
        with self.assertRaises(ValueError):
            retract(self.root, 'one', 'again', '2026-01-03')
        shutil.rmtree(self.root / 'two')
        self.assertIn('removed: two', verify(self.root)[1])

    def test_not_frozen(self):
        self.assertEqual(verify(self.root), (False, ['not frozen'], []))

    def test_multi_rule_pack_freeze(self):
        pack = Path(__file__).resolve().parents[1] / 'packs/multi_rule_factory'
        self.assertEqual(verify(pack), (True, [], []))
        data = json.loads((pack / 'FREEZE.json').read_text())
        lineage = json.loads((pack / 'lineage.json').read_text())
        self.assertEqual(data['version'], '1.0.0')
        self.assertEqual(len(data['tasks']), 40)
        self.assertEqual(set(data['tasks']), {task['id'] for task in lineage['tasks']})
        self.assertEqual(data['revisions'], [])
        self.assertEqual(data['generator'], {key: lineage[key] for key in ('generator', 'generator_version', 'seed', 'count_requested')})

    def test_quality_profile(self):
        profile = quality_profile()
        expected = {key: profile[key] for key in ('name', 'version', 'digest')}
        path = self.root / 'FREEZE.json'
        freeze(self.root, '1', '2026-01-01')
        data = json.loads(path.read_text())
        self.assertEqual(data.pop('quality_profile'), expected)
        path.write_text(json.dumps(data))
        self.assertEqual(verify(self.root), (True, [], []))
        data['quality_profile'] = {'name': 'old', 'version': 0, 'digest': '0' * 64}
        path.write_text(json.dumps(data))
        self.assertEqual(freeze(self.root, '2', '2026-01-02', revise=True, reason='revision'), 'revised')
        self.assertEqual(json.loads(path.read_text())['quality_profile'], expected)

    def test_generated_files_do_not_change_freeze(self):
        freeze(self.root, '1', '2026-01-01')
        task = self.root / 'one'
        (task / '.DS_Store').write_bytes(b'noise')
        (task / 'other.pyc').write_bytes(b'noise')
        (task / '__pycache__').mkdir()
        (task / '__pycache__' / 'anything').write_bytes(b'noise')
        self.assertEqual(verify(self.root), (True, [], []))


class TrialFreezeTests(unittest.TestCase):
    setUp = test_trials.TrialTests.setUp
    run_script = test_trials.TrialTests.run_script

    def test_resume_from_another_working_directory(self):
        _, first = self.run_script(['DONE'])
        self.runner.calls.clear()
        previous = Path.cwd()
        try:
            os.chdir(self.args.task_dir)
            _, resumed = self.run_script([])
        finally:
            os.chdir(previous)
        self.assertEqual(resumed, first)
        self.assertEqual(self.runner.calls, [])

    def test_config_and_fenced_done_and_resume(self):
        _, record = self.run_script(['```bash\nDONE\n```'])
        self.assertEqual(record['finish'], 'done')
        self.assertEqual(record['config']['task_digest'], digest_json(task_digest(self.args.task_dir)))
        self.assertEqual(record['config']['pack_version'], '0.5.2')
        self.assertFalse(any(c[0] == 'command' and 'timeout' in c[1][0] for c in self.runner.calls))
        self.args.base_url += '/different'
        with self.assertRaisesRegex(ValueError, 'base_url'):
            self.run_script([])
