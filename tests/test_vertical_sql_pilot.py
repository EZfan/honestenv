import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'packs/vertical_sql_pilot'
TASKS = sorted(p for p in ROOT.iterdir() if p.is_dir())
OUTPUTS = {
    'dirty-recovery': ['ledger.sqlite'],
    'joined-ledger': ['export.json', 'transformed.json', 'totals.json'],
    'schema-drift': ['source.sqlite', 'report.csv'],
    'bounded-topk': ['query.sql'],
    'precision-window': ['query.sql'],
}


class VerticalSqlPilotTests(unittest.TestCase):
    def run_candidate(self, task, candidate, literal=False, omit=None):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory)
            for db in (task / 'environment').glob('*.sqlite'):
                shutil.copy(db, app / db.name)
            if literal:
                (app / 'report.csv').write_text('1,Ada,41\n2,Lin,7\n')
                (app / 'totals.json').write_text('[{"id":1,"name":"Ada","total":41},{"id":2,"name":"Lin","total":7}]')
            elif candidate.suffix == '.sql':
                shutil.copy(candidate, app / 'query.sql')
            else:
                script = candidate.read_text().replace('/app/', str(app) + '/')
                subprocess.run(['sh', '-c', script], check=True, capture_output=True)
            if omit:
                (app / omit).unlink()
            result = subprocess.run([sys.executable, str(task / 'tests/verify.py'),
                                     *(str(app / name) for name in OUTPUTS[task.name])],
                                    capture_output=True)
            return result.returncode == 0

    def test_solutions_and_counterexamples(self):
        for task in TASKS:
            with self.subTest(task=task.name):
                alternatives = list((task / 'audit').glob('alternative.*'))
                counters = list((task / 'audit').glob('counterexample.*'))
                self.assertEqual(len(alternatives), 1)
                self.assertEqual(len(counters), 1)
                self.assertTrue(self.run_candidate(task, task / 'solution/solve.sh'))
                self.assertTrue(self.run_candidate(task, alternatives[0]))
                self.assertFalse(self.run_candidate(task, counters[0]))

    def test_literal_results_do_not_repair_state_or_pipeline(self):
        for name in ('dirty-recovery', 'joined-ledger', 'schema-drift'):
            with self.subTest(task=name):
                self.assertFalse(self.run_candidate(ROOT / name, None, literal=True))

    def test_joined_pipeline_requires_each_artifact(self):
        task = ROOT / 'joined-ledger'
        for name in OUTPUTS[task.name]:
            with self.subTest(missing=name):
                self.assertFalse(self.run_candidate(task, task / 'solution/solve.sh', omit=name))

    def test_bounded_topk_accepts_plain_group_by(self):
        task = ROOT / 'bounded-topk'
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / 'plain.sql'
            candidate.write_text('SELECT user, sum(score) AS total FROM scores GROUP BY user ORDER BY total DESC, user LIMIT 3;')
            self.assertTrue(self.run_candidate(task, candidate))
