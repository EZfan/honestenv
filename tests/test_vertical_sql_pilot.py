import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent / 'packs/vertical_sql_pilot'
TASKS = sorted(p for p in ROOT.iterdir() if p.is_dir())


@pytest.mark.parametrize('task', TASKS, ids=lambda p: p.name)
def test_solutions_and_counterexamples(task, tmp_path):
    script = (task / 'solution/solve.sh').read_text()
    output = tmp_path / 'query.sql'
    script = script.replace('/app/query.sql', str(output))
    subprocess.run(['sh', '-c', script], check=True)
    verifier = task / 'tests/verify.py'
    for candidate, expected in ((output, True), (task / 'variants/legal.sql', True),
                                (task / 'variants/counterexample.sql', False)):
        result = subprocess.run([sys.executable, str(verifier), str(candidate)], capture_output=True)
        assert (result.returncode == 0) == expected, result.stderr.decode()
