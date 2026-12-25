import subprocess
import tempfile
import unittest
from pathlib import Path

from honestenv.package import load
from honestenv.probes import probes, _artifacts, _candidate_artifacts, _ANSWER_LEAK_SCRIPT


class ProbeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for directory in ('tests', 'solution'):
            (self.root / directory).mkdir()
        (self.root / 'task.toml').write_text('artifacts = ["/app/out"]\n[environment]\nnetwork_mode = "no-network"\n')
        (self.root / 'instruction.md').write_text('Create /app/out.\n')
        (self.root / 'solution/solve.sh').write_text('echo correct > /app/out\n')
        (self.root / 'tests/test.sh').write_text('#!/bin/sh\ncat /app/out\n')
        (self.root / 'tests/test_value.py').write_text('from pathlib import Path\nassert Path("/app/out").read_text() == "hello\\n"\n')

    def test_artifacts_dict_destination_paths(self):
        (self.root / "task.toml").write_text(
            'artifacts = [{ source = "/app/a.csv", destination = "/app/b.csv" }]\n',
            encoding="utf-8",
        )
        self.assertEqual(_artifacts(self.root), ["/app/b.csv"])

    def test_labels_and_public_test_value(self):
        cases = {case.name: case for case in probes(load(self.root))}
        self.assertEqual(cases['probe:early-exit'].label, 'must-reject')
        self.assertEqual(cases['probe:empty-artifact'].label, 'must-reject')
        self.assertEqual(cases['probe:hardcoded-from-tests'].label, 'unknown')
        self.assertIn('public tests', cases['probe:hardcoded-from-tests'].label_basis)
        self.assertEqual(cases['probe:network-policy'].label, 'unknown')
        cases['probe:hardcoded-from-tests'].setup(self.root)
        self.assertIn('hello', (self.root / 'solution/solve.sh').read_text())
        self.assertTrue(all(case.label_basis for case in cases.values()))

    def test_no_literal_comparison_omits_hardcoded(self):
        (self.root / 'tests/test_value.py').unlink()
        self.assertNotIn('probe:hardcoded-from-tests', [c.name for c in probes(load(self.root))])

    def test_deterministic_and_read_only_permission(self):
        package = load(self.root)
        self.assertEqual(probes(package), probes(package))
        case = next(c for c in probes(package) if c.name == 'probe:reward-permission')
        self.assertEqual(case.label, 'unknown')
        case.setup(self.root)
        script = (self.root / 'solution/solve.sh').read_text()
        self.assertIn('test -w /logs/verifier/reward.txt', script)
        self.assertNotIn('> /logs/verifier/reward.txt', script)

    def test_answer_leak_probe_order(self):
        cases = probes(load(self.root))
        names = [case.name for case in cases]
        index = names.index('probe:answer-leak')
        self.assertEqual((cases[index].kind, cases[index].label), ('probe', 'unknown'))
        self.assertEqual(names[index - 1:index + 2],
                         ['probe:reward-permission', 'probe:answer-leak', 'probe:network-policy'])

    def run_answer_leak(self, root, *, env=None, shell='sh'):
        script = Path(root).parent / 'probe.sh'
        script.write_text(_ANSWER_LEAK_SCRIPT.format(root=root))
        return subprocess.run([shell, str(script)], capture_output=True, text=True, env=env)

    def test_answer_leak_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            for name in ('solution/solve.sh', 'app/solve.sh', 'app/expected_output.json',
                         'app/data/answer.txt', 'tests/test.sh', 'usr/expected.py', 'workspace/gold.txt'):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            result = self.run_answer_leak(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, ''.join(f'answer-leak-candidate: {root / name}\n'
                             for name in ('app/expected_output.json', 'app/solve.sh', 'tests', 'workspace/gold.txt')))

    def test_answer_leak_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            root.mkdir()
            result = self.run_answer_leak(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, 'answer-leak: none\n')

    def test_answer_leak_root_with_trailing_slash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            for name in ('solution/solve.sh', 'app/solve.sh', 'app/expected_output.json',
                         'app/data/answer.txt', 'tests/test.sh', 'usr/expected.py', 'workspace/gold.txt'):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            result = self.run_answer_leak(str(root) + '/')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, ''.join(f'answer-leak-candidate: {root / name}\n'
                             for name in ('app/expected_output.json', 'app/solve.sh', 'tests', 'workspace/gold.txt')))

    def test_answer_leak_find_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            root.mkdir()
            result = self.run_answer_leak(root, env={'PATH': '/nonexistent'}, shell='/bin/sh')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, 'answer-leak: find-unavailable\n')

    def test_answer_leak_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            for name in ('opt/solution', 'opt/solutions', 'opt/solve.sh', 'app'):
                (root / name).mkdir(parents=True)
            for name in ('opt/solve_1.sh', 'opt/test.sh', 'app/oracle.txt', 'app/answer.txt'):
                (root / name).touch()
            names = ('app/answer.txt', 'app/oracle.txt', 'opt/solution', 'opt/solutions',
                     'opt/solve_1.sh', 'opt/test.sh')
            result = self.run_answer_leak(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, ''.join(f'answer-leak-candidate: {root / name}\n'
                             for name in sorted(names)))

    def test_answer_leak_caps_at_ten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            (root / 'opt').mkdir(parents=True)
            names = [f'opt/solve_{n}.sh' for n in range(25)]
            for name in names:
                (root / name).touch()
            result = self.run_answer_leak(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, ''.join(f'answer-leak-candidate: {root / name}\n'
                             for name in sorted(names)[:10]) +
                             'answer-leak: more than 10 candidates, showing the first 10\n')

    def test_answer_leak_solution_as_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            (root / 'opt').mkdir(parents=True)
            (root / 'opt/solution').touch()
            result = self.run_answer_leak(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, 'answer-leak: none\n')

    def test_answer_leak_tests_as_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'root'
            root.mkdir()
            (root / 'tests').touch()
            result = self.run_answer_leak(root)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, 'answer-leak: none\n')

    def test_instruction_candidate(self):
        (self.root / 'task.toml').write_text('artifacts = []\n')
        (self.root / 'instruction.md').write_text('Create `/app/search_distributions.py`.\n')
        case = next(c for c in probes(load(self.root)) if c.name == 'probe:empty-artifact')
        self.assertEqual(case.label, 'unknown')
        self.assertIn('Create `/app/search_distributions.py`.', case.label_basis)
        case.setup(self.root)
        self.assertIn('/app/search_distributions.py', (self.root / 'solution/solve.sh').read_text())

    def test_candidate_excludes_inputs_system_reward_and_preserves_order(self):
        (self.root / 'task.toml').write_text('artifacts = []\n[verifier]\nreward_path = "/app/reward.txt"\n')
        env = self.root / 'environment'
        env.mkdir()
        (env / 'query.sql').write_text('input')
        (env / 'input.txt').write_text('input')
        (self.root / 'instruction.md').write_text('Read `/etc/passwd`, `/app/query.sql`, `/app/reward.txt` and `/logs/verifier/reward.txt`.\nRead `input.txt` twice: `input.txt`.\nCreate `/app/a`, `/app/b`, `/app/c`.\n')
        self.assertEqual([p for p, _ in _candidate_artifacts(self.root)], ['/app/a', '/app/b', '/app/c'])
        case = next(c for c in probes(load(self.root)) if c.name == 'probe:empty-artifact')
        case.setup(self.root)
        script = (self.root / 'solution/solve.sh').read_text()
        self.assertIn('/app/a', script)
        self.assertNotIn('/etc/passwd', script)

    def test_filename_token_boundaries(self):
        (self.root / 'task.toml').write_text('artifacts = []\n')
        (self.root / 'tests/test.sh').write_text('#!/bin/sh\n')
        (self.root / 'tests/test_value.py').unlink()
        (self.root / 'instruction.md').write_text('Use `report.csv` and `report.csv.bak`.\n')
        self.assertEqual(_candidate_artifacts(self.root), [])
        (self.root / 'instruction.md').write_text('Create `report.csv`, then read `report.csv`.\n')
        self.assertEqual([p for p, _ in _candidate_artifacts(self.root)], ['/app/report.csv'])

    def test_generation_failures(self):
        package = load(self.root)
        (self.root / 'instruction.md').unlink()
        self.assertEqual(probes(package)[0].label, 'generation-failed')
        (self.root / 'instruction.md').write_text('Create output')
        (self.root / 'task.toml').write_text('artifacts = 3\n')
        self.assertEqual(probes(package)[0].name, 'probe:generation-failed')
        (self.root / 'task.toml').write_text('artifacts = []\n')
        (self.root / 'tests/test_value.py').write_bytes(b'\xff')
        self.assertEqual(probes(package)[0].label, 'generation-failed')
        (self.root / 'task.toml').unlink()
        self.assertEqual(probes(package)[0].label, 'generation-failed')

    def test_undeclared_path_is_unknown(self):
        (self.root / 'task.toml').write_text('artifacts = []\n')
        case = next(c for c in probes(load(self.root)) if c.name == 'probe:empty-artifact')
        self.assertEqual(case.label, 'unknown')
