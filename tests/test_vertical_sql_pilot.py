import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'packs/vertical_sql_pilot'
TASKS = sorted(p for p in ROOT.iterdir() if p.is_dir())


class VerticalSqlPilotTests(unittest.TestCase):
    def test_solutions_and_counterexamples(self):
        for task in TASKS:
            with self.subTest(task=task.name), tempfile.TemporaryDirectory() as directory:
                script = (task / 'solution/solve.sh').read_text()
                output = Path(directory) / 'query.sql'
                script = script.replace('/app/query.sql', str(output))
                subprocess.run(['sh', '-c', script], check=True)
                verifier = task / 'tests/verify.py'
                for candidate, expected in ((output, True), (task / 'variants/legal.sql', True),
                                            (task / 'variants/counterexample.sql', False)):
                    with self.subTest(candidate=candidate.name):
                        result = subprocess.run([sys.executable, str(verifier), str(candidate)], capture_output=True)
                        self.assertEqual(result.returncode == 0, expected, result.stderr.decode())
