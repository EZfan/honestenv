import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from honestenv import factory


class FactoryNaiveBaselineTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.spec = next(factory.generate(31, 1, 'multi-rule-v1'))
        self.root = factory.materialize(self.spec, self.base / self.spec['id'])
        self.naive = self.base / '.naive'
        self.expected = (self.naive / '31-0.sh').read_bytes()
        self.scripts = []

    def run_gate(self):
        class FakeRunner:
            def build(self, *args):
                return SimpleNamespace(returncode=0, stderr='')

            def rm(self, *args, **kwargs):
                return SimpleNamespace(returncode=0)

        def run_case(runner, package, case, *args):
            if case.name == 'naive-baseline':
                copied = self.base / 'copy'
                shutil.copytree(package.root, copied)
                case.setup(copied)
                self.scripts.append((copied / 'solution/solve.sh').read_bytes())
            reward = 1 if case.name == 'oracle' else 0
            return {'status': 'checked', 'reward': reward, 'rewards': [reward, reward],
                    'evidence': 'solve rc=0;', 'test_rcs': [0, 0]}

        with patch('honestenv.runner.DockerRunner', FakeRunner), \
                patch('honestenv.runner._docker_case', side_effect=run_case):
            return factory._docker_gates(self.root)['naive-baseline']

    def assert_script(self, result, source):
        self.assertEqual(result['status'], 'checked')
        self.assertEqual(self.scripts, [self.expected])
        self.assertEqual(result['script_source'], source)
        self.assertEqual(result['script_sha256'], hashlib.sha256(self.expected).hexdigest())

    def assert_error(self, result, check):
        self.assertEqual(result['status'], 'error')
        self.assertFalse(result['passed'])
        self.assertIn(check, result['evidence'])
        self.assertEqual(self.scripts, [])

    def test_workdir_script(self):
        with patch.object(factory, 'materialize', side_effect=AssertionError('unexpected regeneration')) as materialize:
            result = self.run_gate()
        materialize.assert_not_called()
        self.assert_script(result, 'workdir')

    def test_regenerated_script(self):
        shutil.rmtree(self.naive)
        (self.base / 'lineage.json').write_text(json.dumps({'tasks': [
            {'id': self.spec['id'], 'parameters_sha256': factory._hash(self.spec['parameters'])}]}))
        self.assert_script(self.run_gate(), 'generator')

    def test_id_mismatch(self):
        self.root = factory.materialize(self.spec, self.base / '031-0')
        shutil.rmtree(self.naive)
        result = self.run_gate()
        self.assert_error(result, 'id check')
        self.assertEqual(result['evidence'], "id check failed: generated id '31-0' differs from directory '031-0'")

    def test_content_mismatch(self):
        shutil.rmtree(self.naive)
        path = self.root / 'instruction.md'
        data = path.read_bytes()
        path.write_bytes(b'!' + data[1:])
        self.assert_error(self.run_gate(), 'content check')

    def test_lineage_mismatch(self):
        shutil.rmtree(self.naive)
        (self.base / 'lineage.json').write_text(json.dumps({'tasks': [
            {'id': self.spec['id'], 'parameters_sha256': '0' * 64}]}))
        self.assert_error(self.run_gate(), 'lineage check')
