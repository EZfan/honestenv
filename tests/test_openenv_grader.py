import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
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

    def test_default_probe_labels_control_failure(self):
        modules = {name: types.ModuleType(name) for name in
                   ('openenv', 'openenv.validation', 'openenv.validation.report')}
        modules['openenv.validation.report'].CheckResult = Result
        package = types.SimpleNamespace(root=Path('/task'), content_hash='abc123')
        cases = [types.SimpleNamespace(name='probe:early-exit', label='must-reject'),
                 types.SimpleNamespace(name='probe:empty-artifact', label='unknown')]
        runner = types.SimpleNamespace(
            build=lambda *_: types.SimpleNamespace(returncode=0),
            rm=lambda *args, **kwargs: types.SimpleNamespace(returncode=0))
        with patch.dict(sys.modules, modules), \
             patch('honestenv.package.load', return_value=package), \
             patch('honestenv.probes.probes', return_value=cases), \
             patch('honestenv.runner.DockerRunner', return_value=runner):
            for early_reward, empty_reward, expected in ((1, 0, 'fail'), (0, 1, 'pass'), (0, 0, 'pass')):
                with self.subTest(early_reward=early_reward, empty_reward=empty_reward):
                    results = [{'status': 'checked', 'reward': value, 'evidence': ''}
                               for value in (early_reward, empty_reward)]
                    with patch('honestenv.plugins.run_case', side_effect=results):
                        result = BehaviorProbeGrader().run(types.SimpleNamespace(root='/task'))
                    self.assertEqual(result.status, expected)
                    self.assertTrue(any('unknown' in entry for entry in result.evidence))
                    self.assertTrue(any('must-reject' in entry for entry in result.evidence))

    def test_default_build_errors(self):
        modules = {name: types.ModuleType(name) for name in
                   ('openenv', 'openenv.validation', 'openenv.validation.report')}
        modules['openenv.validation.report'].CheckResult = Result
        package = types.SimpleNamespace(root=Path('/task'), content_hash='abc123')
        cases = [types.SimpleNamespace(name='probe:early-exit'), types.SimpleNamespace(name='probe:empty-artifact')]
        with patch.dict(sys.modules, modules), \
             patch('honestenv.package.load', return_value=package), \
             patch('honestenv.probes.probes', return_value=cases), \
             patch('honestenv.runner.DockerRunner') as runner:
            runner.return_value.rm.return_value = types.SimpleNamespace(returncode=0)
            for exc in (subprocess.TimeoutExpired('docker build', 120), KeyError('build')):
                with self.subTest(exc=exc):
                    runner.return_value.build.side_effect = exc
                    result = BehaviorProbeGrader().run(types.SimpleNamespace(root='/task'))
                    self.assertEqual(result.status, 'error')
                    self.assertTrue(result.evidence[0].startswith(type(exc).__name__ + ':'))
            for cleanup_error in (None, OSError('cleanup')):
                with self.subTest(cleanup_error=cleanup_error):
                    runner.return_value.build.side_effect = subprocess.TimeoutExpired('docker build', 120)
                    runner.return_value.rm.return_value = types.SimpleNamespace(returncode=1, stderr='cleanup')
                    runner.return_value.rm.side_effect = cleanup_error
                    result = BehaviorProbeGrader().run(types.SimpleNamespace(root='/task'))
                    self.assertEqual(result.status, 'error')
                    self.assertTrue(result.evidence[0].startswith('TimeoutExpired:'))
                    self.assertIn('Docker image cleanup failed: cleanup', result.evidence)
