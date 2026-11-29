import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from honestenv.plugins.openenv_grader import HonestEnvGrader, BehaviorProbeGrader


class Result:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class GraderTests(unittest.TestCase):
    def test_duck_contract_and_fail_closed(self):
        modules = {name: types.ModuleType(name) for name in
                   ('openenv', 'openenv.validation', 'openenv.validation.report')}
        modules['openenv.validation.report'].CheckResult = Result
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, modules):
            from pathlib import Path
            root = Path(directory)
            (root / 'tests').mkdir()
            (root / 'task.toml').write_text('artifacts = ["/app/out"]\n')
            (root / 'tests/test.sh').write_text('grep hello /app/out\n')
            grader = HonestEnvGrader()
            self.assertTrue(grader.applies_to(object()))
            self.assertEqual(grader.check_id, 'static.honestenv_incremental')
            result = grader.run(types.SimpleNamespace(root=root))
            self.assertEqual(result.status, 'fail')
            self.assertTrue(any('HE-004' in s for s in result.evidence))
            (root / 'tests/test.sh').unlink()
            self.assertEqual(grader.run(types.SimpleNamespace(root=root)).status, 'error')

    def test_behavior_probes(self):
        modules = {name: types.ModuleType(name) for name in
                   ('openenv', 'openenv.validation', 'openenv.validation.report')}
        modules['openenv.validation.report'].CheckResult = Result
        def broken(_):
            raise RuntimeError('probe failed')
        with patch.dict(sys.modules, modules):
            for probes, expected in (([], 'skip'), ([lambda _: (False, 'found')], 'fail'),
                                     ([lambda _: (True, 'clean')], 'pass'), ([broken], 'error')):
                with self.subTest(expected=expected):
                    self.assertEqual(BehaviorProbeGrader(probes).run(object()).status, expected)

    def test_default_unavailable_docker_skips(self):
        modules = {name: types.ModuleType(name) for name in
                   ('openenv', 'openenv.validation', 'openenv.validation.report')}
        modules['openenv.validation.report'].CheckResult = Result
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, modules):
            from pathlib import Path
            from honestenv.factory import materialize, generate
            root = materialize(next(generate(7, 1)), Path(directory))
            with patch('honestenv.runner.DockerRunner', side_effect=ValueError('Docker unavailable')):
                result = BehaviorProbeGrader().run(types.SimpleNamespace(root=root))
            self.assertEqual(result.status, 'skip')
            self.assertIn('Docker unavailable', ' '.join(result.evidence))
