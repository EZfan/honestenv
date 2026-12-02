import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from honestenv.package import load
from honestenv.runner import NopCase, _docker_case


class RunnerSolveStdoutTests(unittest.TestCase):
    def run_case(self, stdout):
        package = load(Path(__file__).resolve().parents[1] / 'packs/multi_rule_factory/31-1')
        runner = MagicMock()
        ok = SimpleNamespace(returncode=0, stdout='', stderr='')
        runner.run.return_value = runner.cp.return_value = runner.rm.return_value = ok

        def execute(cid, args, timeout):
            if args == ['bash', '/solution/solve.sh']:
                return SimpleNamespace(returncode=0, stdout=stdout, stderr='')
            if args[0] == 'cat':
                return SimpleNamespace(returncode=0, stdout='0', stderr='')
            return ok

        runner.exec.side_effect = execute
        result = _docker_case(runner, package, NopCase(), 'tag', 10, 1, time.monotonic() + 30, 'none')
        self.assertEqual(result['status'], 'checked', result['evidence'])
        self.assertEqual(result['reward'], 0)
        return result['details']

    def test_retains_last_twenty_nonempty_lines(self):
        lines = [str(i) for i in range(25)]
        details = self.run_case('\n' + '\n \n'.join(lines) + '\n')
        self.assertEqual(details['solve_stdout'], lines[-20:])
        self.assertNotIn('stderr_tail', details)

    def test_omits_whitespace_only_stdout(self):
        details = self.run_case(' \n\t\n')
        self.assertNotIn('solve_stdout', details)
