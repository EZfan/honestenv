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
        with patch.object(Path, 'read_bytes', side_effect=PermissionError('denied')):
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

    def sql_cases(self, text, seed=0):
        (self.root / 'solution/solve.sh').write_text(text)
        return {c.name: c for c in mutations(load(self.root), seed) if c.name.startswith('mutation:drop-')}

    def test_drop_order_by_removes_first_top_level_clause(self):
        original = ("ranked AS (SELECT user,total,row_number() OVER (ORDER BY total DESC,user) AS rn FROM totals)\n"
                    "SELECT user,total FROM ranked WHERE rn<=3 ORDER BY rn;\nSELECT x FROM t ORDER BY x;\n")
        case = self.sql_cases(original)['mutation:drop-order-by']
        self.assertEqual(case.setup.text, original.replace('ORDER BY rn;', ';', 1))
        self.assertIn('line 2', case.label_basis)
        self.assertIn('ORDER BY rn', case.label_basis)
        original = original.replace('\n', '\r\n')
        (self.root / 'solution/solve.sh').write_bytes(original.encode())
        case = next(c for c in mutations(load(self.root)) if c.name == 'mutation:drop-order-by')
        self.assertEqual(case.setup.text, original.replace('ORDER BY rn;', ';', 1))

    def test_drop_order_by_skips_window_and_comment_lines(self):
        for text in ('SELECT row_number() OVER (ORDER BY day) FROM t;\n',
                     '-- ORDER BY x;\n', '# ORDER BY x;\n', '"ORDER BY x"\n',
                     "SELECT x FROM t ORDER BY 'x';\n"):
            with self.subTest(text=text):
                self.assertNotIn('mutation:drop-order-by', self.sql_cases(text))

    def test_drop_having_removes_top_level_clause(self):
        text = 'SELECT user, SUM(amount) AS total FROM events GROUP BY user HAVING SUM(amount) >= 5991 ORDER BY total DESC, user ASC LIMIT 1;\n'
        case = self.sql_cases(text)['mutation:drop-having']
        self.assertEqual(case.setup.text, text.replace('HAVING SUM(amount) >= 5991 ', ''))
        self.assertIn('line 1', case.label_basis)
        self.assertIn('HAVING SUM(amount) >= 5991', case.label_basis)
        for end in ('LIMIT 1;', 'OFFSET 2;', 'FETCH FIRST 1 ROW ONLY;', ';'):
            original = f'SELECT x FROM t GROUP BY x having sum(x) > 3 {end}\n'
            self.assertEqual(self.sql_cases(original)['mutation:drop-having'].setup.text,
                             f'SELECT x FROM t GROUP BY x {end}\n')

    def test_drop_having_absent_without_having(self):
        for text in ('SELECT x FROM (SELECT x FROM t GROUP BY x HAVING count(*) > 1);\n',
                     'SELECT x FROM t GROUP BY x HAVING count(*) > 1\n',
                     '-- HAVING count(*) > 1;\n'):
            with self.subTest(text=text):
                self.assertNotIn('mutation:drop-having', self.sql_cases(text))

    def test_sql_mutations_are_unknown_and_seed_independent(self):
        original = 'SELECT x FROM t GROUP BY x HAVING count(*) > 1 ORDER BY x;\n'
        first, second = self.sql_cases(original, 0), self.sql_cases(original, 7)
        self.assertEqual(set(first), {'mutation:drop-order-by', 'mutation:drop-having'})
        self.assertEqual(first, second)
        self.assertEqual({c.label for c in first.values()}, {'unknown'})

    def test_sql_mutations_keep_other_operators(self):
        solution = self.root / 'solution/solve.sh'
        solution.write_text(solution.read_text() + 'SELECT x FROM t GROUP BY x HAVING count(*) > 1 ORDER BY x;\n')
        self.assertTrue({'mutation:boundary-nudge', 'mutation:drop-order-by', 'mutation:drop-having'}
                        <= {c.name for c in mutations(load(self.root))})


    def test_drop_having_span_ends_at_top_level_terminator(self):
        text = 'SELECT a FROM t GROUP BY a HAVING a IN (SELECT b FROM u ORDER BY b) ORDER BY a LIMIT 3;\n'
        cases = self.sql_cases(text)
        self.assertEqual(cases['mutation:drop-having'].setup.text,
                         text.replace('HAVING a IN (SELECT b FROM u ORDER BY b) ', ''))
        self.assertEqual(cases['mutation:drop-order-by'].setup.text,
                         text.replace('ORDER BY a LIMIT 3;', ';'))

    def test_sql_mutation_text_matching_limits(self):
        for text in ("echo 'ORDER BY x;'\n", 'SELECT 1; -- ORDER BY x;\n', '/* ORDER BY x; */\n'):
            with self.subTest(text=text):
                cases = self.sql_cases(text)
                self.assertEqual(set(cases), {'mutation:drop-order-by'})
                self.assertEqual(cases['mutation:drop-order-by'].label, 'unknown')
        self.assertEqual(self.sql_cases('-- )\nSELECT x FROM t ORDER BY x;\n'), {})
