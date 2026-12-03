import subprocess
import unittest
from pathlib import Path

from honestenv.package import load
from honestenv.probes import Case
from honestenv.runner import NopCase, _docker_case


class Runner:
    def __init__(self, run_error, rm_error):
        self.run_error = run_error
        self.rm_error = rm_error
        self.verifier = None
        self.removed = []
        self.copied_app = []

    def run(self, tag, name, timeout):
        if name.endswith('-verifier'):
            self.verifier = name
            if isinstance(self.run_error, Exception):
                raise self.run_error
            return subprocess.CompletedProcess([], int(bool(self.run_error)), '', self.run_error)
        return subprocess.CompletedProcess([], 0, '', '')

    def cp(self, *args):
        return subprocess.CompletedProcess([], 0, '', '')

    def copy_app(self, agent, verifier):
        self.copied_app.append((agent, verifier))

    def copy_tests(self, *args):
        pass

    def exec(self, cid, args, timeout):
        return subprocess.CompletedProcess([], 0, '0' if args[0] == 'cat' else '', '')

    def rm(self, name, timeout):
        self.removed.append(name)
        stderr = self.rm_error if name == self.verifier else ''
        return subprocess.CompletedProcess([], int(bool(stderr)), '', stderr)


class VerifierCleanupTests(unittest.TestCase):
    def run_case(self, run_error, rm_error=''):
        runner = Runner(run_error, rm_error)
        package = load(Path(__file__).resolve().parents[1] / 'packs/multi_rule_factory/31-1')
        case = Case('oracle', 'baseline', 'must-accept', 'reference', lambda root: None)
        result = _docker_case(runner, package, case, 'tag', 10, 1, float('inf'), 'none')
        self.assertIsNotNone(runner.verifier)
        self.assertIn(runner.verifier, runner.removed)
        self.assertIn(runner.verifier.removesuffix('-verifier'), runner.removed)
        return result

    def test_verifier_run_timeout(self):
        result = self.run_case(subprocess.TimeoutExpired('docker run', 10))
        self.assertEqual(result['status'], 'timeout')

    def test_verifier_run_nonzero(self):
        result = self.run_case('start failed')
        self.assertEqual(result['status'], 'error')
        self.assertEqual(result['evidence'], 'run verifier: start failed')

    def test_verifier_not_created(self):
        result = self.run_case('start failed', 'Error response from daemon: No such container: verifier')
        self.assertEqual(result['status'], 'error')
        self.assertEqual(result['evidence'], 'run verifier: start failed')

    def test_verifier_cleanup_failed(self):
        result = self.run_case('start failed', 'daemon unavailable')
        self.assertEqual(result['status'], 'error')
        self.assertEqual(result['evidence'], 'run verifier: start failed; container cleanup failed: daemon unavailable')

    def test_must_reject_verifier_cleanup(self):
        runner = Runner('', '')
        package = load(Path(__file__).resolve().parents[1] / 'packs/multi_rule_factory/31-1')
        result = _docker_case(runner, package, NopCase(), 'tag', 10, 1, float('inf'), 'none')
        self.assertIsNotNone(runner.verifier)
        self.assertEqual((result['status'], result['containers'], result['details']['mode'], result['passed']),
                         ('checked', 2, 'separate', True))
        agent = runner.verifier.removesuffix('-verifier')
        self.assertIn(runner.verifier, runner.removed)
        self.assertIn(agent, runner.removed)
        self.assertEqual(runner.copied_app, [(agent, runner.verifier)])
