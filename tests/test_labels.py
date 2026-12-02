import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from honestenv import cli
from honestenv.labels import apply_labels
from honestenv.package import load
from honestenv.probes import Case
from honestenv.runner import _case_summary, audit
from honestenv.variants import variants


class LabelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.task = self.root / 'task'
        for directory in ('audit', 'environment', 'solution', 'tests'):
            (self.task / directory).mkdir(parents=True)
        (self.task / 'task.toml').write_text('')
        (self.task / 'solution/solve.sh').write_text('exit 0\n')
        (self.task / 'tests/test.sh').write_text('echo 0 > /logs/verifier/reward.txt\n')
        self.state = self.root / 'state.json'
        self.path = self.task / 'audit/labels.toml'
        self.case = Case('mutation:example', 'mutation', 'unknown', 'generated', lambda root: None, {'original': 1})

    def entry(self, *, case='mutation:example', label='must-reject', status='confirmed'):
        text = f'[[label]]\ncase = "{case}"\nlabel = "{label}"\nstatus = "{status}"\nbasis = "reviewed"\n'
        if status == 'confirmed':
            text += 'confirmed_by = "maintainer"\nconfirmed_on = "2026-12-02"\n'
        return text

    def apply(self, text, cases=None):
        self.path.write_text(text)
        return apply_labels(load(self.task), [self.case] if cases is None else cases)

    def fake_audit(self):
        fake = MagicMock()
        result = SimpleNamespace(returncode=0, stdout='', stderr='')
        for name in ('build', 'run', 'cp', 'rm'):
            getattr(fake, name).return_value = result
        fake.exec.side_effect = lambda cid, args, timeout: (
            SimpleNamespace(returncode=0, stdout='0', stderr='') if args[0] == 'cat' else result)
        stack = contextlib.ExitStack()
        stack.enter_context(patch('honestenv.runner.DockerRunner', return_value=fake))
        stack.enter_context(patch('honestenv.runner.probes', return_value=[]))
        stack.enter_context(patch('honestenv.runner.mutations', return_value=[self.case]))
        return stack

    def summary(self, case):
        return _case_summary([dict(name=case.name, kind=case.kind, label=case.label,
                                   status='checked', rewards=[0], test_rcs=[0])])

    def test_confirmed_must_reject_enters_kill_rate(self):
        case, = self.apply(self.entry())
        rate = self.summary(case)['kill_rate']
        self.assertEqual((rate['judged'], rate['killed'], rate['rate']), (1, 1, 1.0))
        self.assertEqual(self.case.label, 'unknown')
        self.assertEqual(self.case.details, {'original': 1})

    def test_candidate_and_disputed_stay_unknown(self):
        generated = Case(self.case.name, self.case.kind, 'must-reject', 'generated', self.case.setup)
        for status in ('candidate', 'disputed'):
            with self.subTest(status=status):
                case, = self.apply(self.entry(status=status), [generated])
                self.assertEqual(case.label, 'unknown')
                self.assertEqual(case.details, {'label_status': status, 'label_declared': 'must-reject'})
                self.assertEqual(self.summary(case)['kill_rate']['judged'], 0)

    def test_deprecated_case_is_not_planned(self):
        self.path.write_text(self.entry(status='deprecated'))
        with self.fake_audit():
            state = audit(self.task, self.state, tier='docker')
        self.assertTrue(state['complete'])
        self.assertEqual({row['name'] for row in state['results'].values()}, {'nop', 'tests-precreate'})
        self.assertEqual(state['summary']['cases']['planned'], 2)

    def test_confirmed_must_accept_enters_false_rejection_rate(self):
        case, = self.apply(self.entry(label='must-accept'))
        rate = self.summary(case)['false_rejection_rate']
        self.assertEqual((rate['judged'], rate['rejected'], rate['rate']), (1, 1, 1.0))

    def test_result_records_label_status(self):
        self.path.write_text(self.entry() + self.entry(case='nop', status='candidate'))
        with self.fake_audit():
            state = audit(self.task, self.state, tier='docker')
        baseline = next(row for row in state['results'].values() if row['name'] == 'nop')
        self.assertEqual((baseline['label'], baseline['details']['label_status']), ('unknown', 'candidate'))
        row = next(row for row in state['results'].values() if row['name'] == self.case.name)
        self.assertEqual(row['status'], 'checked')
        self.assertEqual(row['label'], 'must-reject')
        self.assertEqual(row['label_basis'], 'audit/labels.toml: reviewed')
        for k, value in {'original': 1, 'label_status': 'confirmed', 'label_declared': 'must-reject',
                         'confirmed_by': 'maintainer', 'confirmed_on': '2026-12-02'}.items():
            self.assertEqual(row['details'][k], value)

    def test_no_file_keeps_generated_labels(self):
        (self.task / 'audit/counterexample.sh').write_text('exit 0\n')
        package = load(self.task)
        cases = list(variants(package))
        self.assertEqual(apply_labels(package, cases), cases)
        self.assertEqual((cases[0].name, cases[0].label), ('variant:counterexample.sh', 'must-reject'))

    def test_unknown_case_name_is_rejected(self):
        with self.assertRaisesRegex(ValueError, 'audit/labels.toml: no generated case named "typo"'):
            self.apply(self.entry(case='typo'))

    def test_malformed_file_is_rejected(self):
        valid = self.entry()
        candidate = self.entry(status='candidate')
        for text in ('not TOML', '[]', 'label = []', valid.replace('basis = "reviewed"\n', ''),
                     valid.replace('must-reject', 'maybe'), valid.replace('confirmed"', 'done"'),
                     valid + 'unexpected = 1\n', valid + valid,
                     valid.replace('confirmed_by = "maintainer"\n', ''),
                     valid.replace('2026-12-02', '2026-13-40'),
                     valid.replace('2026-12-02', '2026-12-02T00:00'),
                     valid.replace('2026-12-02', '20260101'),
                     valid.replace('2026-12-02', '2026-W01-1'),
                     candidate + 'confirmed_by = "maintainer"\n'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, '^audit/labels.toml: '):
                self.apply(text)
        with self.assertRaisesRegex(ValueError, "unknown status 'done'"):
            self.apply(self.entry(status='done') + 'confirmed_by = "maintainer"\nconfirmed_on = "2026-12-02"\n')
        with self.assertRaisesRegex(ValueError, 'missing status'):
            self.apply(candidate.replace('status = "candidate"\n', ''))

    def test_cli_exit_is_2_and_names_the_file(self):
        self.path.write_text(self.entry(case='typo'))
        with self.fake_audit(), patch.object(sys, 'argv', ['honestenv', 'audit', str(self.task),
                '--tier', 'docker', '--out', str(self.state)]), contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.assertEqual(cli.run(), 2)
        self.assertEqual(stderr.getvalue(), 'honestenv: audit/labels.toml: no generated case named "typo"\n')
