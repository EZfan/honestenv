import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from honestenv.package import load
from honestenv.mutations import mutations


class MutationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for directory in ('tests', 'solution', 'environment'):
            (self.root / directory).mkdir()
        (self.root / 'task.toml').write_text('schema_version = "1.4"\n')
        (self.root / 'instruction.md').write_text('Fix /app/out.\n')
        (self.root / 'tests/test.sh').write_text('#!/bin/sh\n')
        (self.root / 'solution/solve.sh').write_text('#!/bin/bash\npython3 -c "print(1 < 2)"\n')

    def test_seed_and_artifact_labels(self):
        (self.root / 'task.toml').write_text('artifacts = ["/app/out"]\n')
        (self.root / 'environment/out').write_text('old')
        package = load(self.root)
        first, second = mutations(package, 7), mutations(package, 7)
        self.assertEqual([(c.name, c.label, c.label_basis) for c in first], [(c.name, c.label, c.label_basis) for c in second])
        for left, right in zip(first, second):
            left.setup(self.root)
            expected = (self.root / 'solution/solve.sh').read_bytes()
            right.setup(self.root)
            self.assertEqual(expected, (self.root / 'solution/solve.sh').read_bytes())
        labels = {c.name: c.label for c in first}
        self.assertEqual(labels['mutation:remove-artifact:/app/out'], 'must-reject')
        self.assertEqual(labels['mutation:restore-artifact:/app/out'], 'must-reject')
        self.assertEqual(labels['mutation:boundary-nudge'], 'unknown')

    def test_instruction_candidates(self):
        (self.root / 'task.toml').write_text('artifacts = []\n')
        (self.root / 'instruction.md').write_text('Create `/app/search_distributions.py`.\n')
        first = mutations(load(self.root), 7)
        second = mutations(load(self.root), 7)
        self.assertEqual(first, second)
        for prefix in ('remove', 'restore'):
            case = next(c for c in first if c.name == f'mutation:{prefix}-artifact:/app/search_distributions.py')
            self.assertEqual(case.label, 'unknown')
            self.assertIn('Create `/app/search_distributions.py`.', case.label_basis)
            if prefix == 'restore':
                self.assertIn('no pre-existing file; restore is a no-op baseline', case.label_basis)

    def test_missing_original_is_generation_failure(self):
        (self.root / 'task.toml').write_text('artifacts = ["/app/missing"]\n')
        cases = mutations(load(self.root))
        failure = next(c for c in cases if c.name == 'mutation:restore-artifact:/app/missing')
        self.assertEqual(failure.label, 'generation-failed')
        self.assertIn('not found', failure.label_basis)
        before = (self.root / 'solution/solve.sh').read_bytes()
        failure.setup(self.root)
        self.assertEqual(before, (self.root / 'solution/solve.sh').read_bytes())

    def test_reference_unreadable(self):
        package = load(self.root)
        with patch.object(Path, 'read_text', side_effect=PermissionError('denied')):
            case = mutations(package)[0]
        self.assertEqual(case.name, 'mutation:generation-failed:reference')
        self.assertEqual(case.label, 'generation-failed')

    def test_boundary_comparisons_and_shift(self):
        solution = self.root / 'solution/solve.sh'
        for expr in ('n != 2', '2 <= n', 'n >= 2', 'n > 2'):
            solution.write_text(f'python3 -c "print({expr})"\n')
            self.assertIn('mutation:boundary-nudge', [c.name for c in mutations(load(self.root))])
        solution.write_text('python3 -c "print(1 << 2)"\n')
        self.assertNotIn('mutation:boundary-nudge', [c.name for c in mutations(load(self.root))])

    def test_truncate_starts_at_first_code(self):
        (self.root / 'solution/solve.sh').write_text('# canary\n#!/bin/bash\n\necho hello\necho next\n')
        self.assertIn('mutation:truncate-solve:4', [c.name for c in mutations(load(self.root))])

    def test_restore_nested_environment_artifact(self):
        (self.root / 'task.toml').write_text('artifacts = ["/app/pkg/out"]\n')
        (self.root / 'environment/pkg').mkdir()
        (self.root / 'environment/pkg/out').write_text('original')
        cases = mutations(load(self.root))
        case = next(c for c in cases if c.name == 'mutation:restore-artifact:/app/pkg/out')
        self.assertEqual(case.label, 'must-reject')
