import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv.runner import audit, _stability_summary, _timing_summary
from honestenv.profile import quality_profile
from honestenv.types import GateReport
import honestenv.cli as cli


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.task = self.root / 'task'
        self.task.mkdir()
        (self.task / 'task.toml').write_text('')
        self.state = self.root / 'state.json'
        self.report = GateReport('test', True, 'ok')

    def test_budget_resume_and_content_identity(self):
        with patch('honestenv.runner.check_schema', return_value=self.report), patch('honestenv.runner.check_lint', return_value=self.report), patch('honestenv.runner.check_baseline', return_value=self.report), patch('honestenv.runner.check_reward_contract', return_value=self.report), patch('honestenv.runner.check_verifier_false_negative', return_value=self.report):
            self.assertFalse(audit(self.task, self.state, max_cases=3)['complete'])
            result = audit(self.task, self.state, resume=True)
            self.assertTrue(result['complete'])
            profile = quality_profile()
            self.assertEqual(result['identity']['profile'], {key: profile[key] for key in ('name', 'version', 'digest')})
            self.assertEqual(json.loads(self.state.read_text()), result)
            (self.task / 'task.toml').write_text('changed')
            with self.assertRaises(ValueError):
                audit(self.task, self.state, resume=True)

    def test_resume_retries_error(self):
        with patch('honestenv.runner.check_schema', side_effect=[RuntimeError('failure'), self.report]) as schema, patch('honestenv.runner.check_lint', return_value=self.report), patch('honestenv.runner.check_baseline', return_value=self.report), patch('honestenv.runner.check_reward_contract', return_value=self.report), patch('honestenv.runner.check_verifier_false_negative', return_value=self.report):
            first = audit(self.task, self.state)
            self.assertEqual(first['results']['task:schema']['status'], 'error')
            result = audit(self.task, self.state, resume=True)
            self.assertEqual(result['results']['task:schema']['status'], 'checked')
            self.assertEqual(schema.call_count, 2)

    def test_lint_subprocess_timeout(self):
        with patch('honestenv.runner.check_schema', return_value=self.report), patch('honestenv.runner.check_baseline', return_value=self.report), patch('honestenv.runner.check_reward_contract', return_value=self.report), patch('honestenv.runner.check_verifier_false_negative', return_value=self.report), patch('honestenv.harbor_cli.subprocess.run', side_effect=subprocess.TimeoutExpired('harbor', 0.1)):
            result = audit(self.task, self.state, timeout_sec=1)
            self.assertEqual(result['results']['task:lint']['status'], 'timeout')

    def test_corrupt_state_returns_exit_two(self):
        for value in ('[]', '{"results": []}', '{"results": {"bad": []}}', '{'):
            with self.subTest(value=value):
                self.state.write_text(value)
                with patch.object(sys, 'argv', ['honestenv', 'audit', str(self.task), '--out', str(self.state), '--resume']), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(cli.run(), 2)

    def test_cli_real_task_passes(self):
        with patch.object(sys, 'argv', ['honestenv', 'audit', 'tasks/version-compare', '--out', str(self.state)]), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.run(), 0)

    def test_output_inside_task_rejected(self):
        with patch.object(sys, 'argv', ['honestenv', 'audit', str(self.task), '--out', str(self.task / 'state.json')]), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.run(), 2)


class DockerAuditTests(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.task = self.root / 'task'
        (self.task / 'environment').mkdir(parents=True)
        (self.task / 'tests').mkdir()
        (self.task / 'task.toml').write_text('')
        (self.task / 'tests' / 'test.sh').write_text('echo 0 > /logs/verifier/reward.txt')
        self.state = self.root / 'state.json'
        self.result = lambda rc=0, out='': SimpleNamespace(returncode=rc, stdout=out, stderr='')
        for name in ('probes', 'mutations'):
            mock = patch(f'honestenv.runner.{name}', return_value=[])
            mock.start()
            self.addCleanup(mock.stop)

    def fake(self, rewards=('0', '0'), rcs=(0, 0)):
        from unittest.mock import MagicMock
        fake = MagicMock()
        fake.build.return_value = self.result()
        fake.run.return_value = self.result()
        fake.cp.return_value = self.result()
        fake.copy_tests.return_value = None
        fake.copy_app.return_value = None
        fake.rm.return_value = self.result()
        from itertools import chain, repeat
        values, codes = iter(chain(rewards, repeat('0'))), iter(chain(rcs, repeat(0)))
        def execute(cid, args, timeout):
            if args[0] == 'cat':
                value = next(values)
                return self.result(1 if value is None else 0, value or '')
            if args[:2] == ['bash', '/tests/test.sh']:
                return self.result(next(codes))
            return self.result()
        fake.exec.side_effect = execute
        return fake

    def test_repeats_and_resume(self):
        fake = self.fake(('0', '1'), (0, 1))
        with patch('honestenv.runner.DockerRunner', return_value=fake):
            state = audit(self.task, self.state, tier='docker', repeats=2)
            result = next(iter(state['results'].values()))
            self.assertFalse(result['passed'])
            self.assertEqual(len(result['verify_s_each']), 2)
            totals = state['summary']['totals']
            self.assertEqual(totals['judgment_changes'], 1)
            self.assertEqual(totals['runtime_anomalies'], 1)
            self.assertEqual(totals['stability'], dict(
                repeats=2, judged_cases=1, changed_cases=0, consistent_cases=1,
                valid_scorings=2, p_upper=1 - 0.05 ** (1 / 2), reason=None))
            resumed = audit(self.task, self.state, tier='docker', repeats=2, resume=True)
            self.assertEqual(resumed['summary']['totals']['stability'], totals['stability'])
            self.assertEqual(resumed['summary']['totals']['timing'], totals['timing'])
            self.assertEqual(fake.build.call_count, 1)
            calls = [call.args[1] for call in fake.exec.call_args_list]
            self.assertLess(calls.index(['mkdir', '-p', '/logs/verifier']), calls.index(['bash', '/tests/test.sh']))

    def test_stability_summary(self):
        with patch('honestenv.runner.DockerRunner', return_value=self.fake(('1',) * 5)):
            state = audit(self.task, self.state, tier='docker', repeats=5)
        totals = state['summary']['totals']
        self.assertEqual(totals['stability'], dict(
            repeats=5, judged_cases=2, changed_cases=0, consistent_cases=2,
            valid_scorings=10, p_upper=1 - 0.05 ** (1 / 10), reason=None))
        self.assertEqual(totals['timing']['verify_s_each']['n'], 10)
        for result in state['results'].values():
            self.assertEqual(len(result['verify_s_each']), 5)
            self.assertLessEqual(sum(result['verify_s_each']), result['verify_s'])

    def test_stability_exclusions(self):
        changed = dict(status='checked', rewards=[1, 1, 0, 1, 1], test_rcs=[0] * 5)
        self.assertEqual(_stability_summary([changed], 5), dict(
            repeats=5, judged_cases=1, changed_cases=1, consistent_cases=0,
            valid_scorings=5, p_upper=None,
            reason='1 judged case(s) changed verdict across repeats; the bound applies to zero observed changes only.'))
        single = _stability_summary([dict(status='checked', rewards=[1], test_rcs=[0])], 1)
        self.assertIsNone(single['p_upper'])
        self.assertEqual(single['reason'], 'repeats is 1: a single scoring cannot show a change.')
        invalid = dict(changed, test_rcs=[1] * 5)
        old = {'status': 'checked'}
        self.assertEqual(_stability_summary([invalid, old], 5), dict(
            repeats=5, judged_cases=0, changed_cases=0, consistent_cases=0,
            valid_scorings=0, p_upper=None, reason='No case was judged.'))
        self.assertEqual(_stability_summary([changed, old], 5), _stability_summary([changed], 5))
        self.assertEqual(_timing_summary([old]), _timing_summary([]))

    def test_quantiles(self):
        for samples, expected in (
            ([], (None, None, None)),
            ([3.0], (3.0, 3.0, 3.0)),
            ([10, 1, 2, 3, 4, 5, 6, 7, 8, 9], (5, 10, 10)),
            ([1, 2, 3, 4], (2, 4, 4)),
        ):
            with self.subTest(samples=samples):
                timing = _timing_summary([{'verify_s_each': samples[:2]},
                                          {'verify_s_each': samples[2:]}, {}])['verify_s_each']
                self.assertEqual(timing, dict(n=len(samples), p50=expected[0],
                                              p95=expected[1], max=expected[2], method='nearest-rank'))

    def test_stability_reference_bounds(self):
        for n, expected, places in ((5, '0.451', 3), (59, '0.0495', 4), (299, '0.0100', 4)):
            with self.subTest(n=n):
                result = dict(status='checked', rewards=[1] * n, test_rcs=[0] * n)
                bound = _stability_summary([result], n)['p_upper']
                self.assertEqual(bound, 1 - 0.05 ** (1 / n))
                self.assertEqual(format(bound, f'.{places}f'), expected)

    def test_summary_killed_and_unknown(self):
        from honestenv.probes import Case, _script
        candidate = Case('mutation:example', 'mutation', 'must-reject', 'declared', _script('exit 0'))
        unknown = Case('probe:observation', 'probe', 'unknown', 'observation', _script('exit 0'))
        with patch('honestenv.runner.DockerRunner', return_value=self.fake()), patch('honestenv.runner.mutations', return_value=[candidate]), patch('honestenv.runner.probes', return_value=[unknown]):
            state = audit(self.task, self.state, tier='docker')
        summary = state['summary']
        self.assertEqual(summary['cases'], {
            'planned': 4,
            'status': {'checked': 4, 'generation-failed': 0, 'error': 0, 'timeout': 0, 'budget-skipped': 0},
            'rows': {
                'baseline:must-reject': dict(planned=2, judged=2, unjudged=0, killed=2, survived=0, mixed=0),
                'mutation:must-reject': dict(planned=1, judged=1, unjudged=0, killed=1, survived=0, mixed=0),
                'probe:unknown': dict(planned=1, judged=1, unjudged=0),
            },
        })
        self.assertEqual(summary['kill_rate'], {'killed': 1, 'judged': 1, 'rate': 1.0, 'reason': None,
                                                'by_kind': {'mutation': {'killed': 1, 'judged': 1}, 'variant': {'killed': 0, 'judged': 0}}})
        self.assertEqual(json.loads(self.state.read_text())['summary'], summary)

    def test_summary_survived(self):
        (self.task / 'audit').mkdir()
        (self.task / 'audit/counterexample.sh').write_text('exit 0\n')
        with patch('honestenv.runner.DockerRunner', return_value=self.fake(('0', '0', '1'))):
            summary = audit(self.task, self.state, tier='docker')['summary']
        self.assertEqual(summary['cases']['rows']['variant:must-reject'],
                         dict(planned=1, judged=1, unjudged=0, killed=0, survived=1, mixed=0))
        self.assertEqual(summary['kill_rate']['rate'], 0.0)
        self.assertEqual(summary['kill_rate']['by_kind']['variant'], {'killed': 0, 'judged': 1})

    def test_summary_mixed(self):
        (self.task / 'audit').mkdir()
        (self.task / 'audit/counterexample.sh').write_text('exit 0\n')
        with patch('honestenv.runner.DockerRunner', return_value=self.fake(('0', '0', '0', '0', '0', '1'))):
            summary = audit(self.task, self.state, tier='docker', repeats=2)['summary']
        self.assertEqual(summary['cases']['rows']['variant:must-reject'],
                         dict(planned=1, judged=1, unjudged=0, killed=0, survived=0, mixed=1))
        self.assertEqual(summary['kill_rate']['rate'], 0.0)
        self.assertEqual(summary['totals']['judgment_changes'], 1)

    def test_summary_fractional_reward(self):
        (self.task / 'audit').mkdir()
        (self.task / 'audit/alternative.sh').write_text('exit 0\n')
        with patch('honestenv.runner.DockerRunner', return_value=self.fake(('0', '0', '0', '0', '0.5', '0.5'))):
            summary = audit(self.task, self.state, tier='docker', repeats=2)['summary']
        self.assertEqual(summary['cases']['rows']['variant:must-accept'],
                         dict(planned=1, judged=1, unjudged=0, accepted=0, rejected=0, mixed=1))

    def test_summary_unjudged(self):
        (self.task / 'audit').mkdir()
        (self.task / 'audit/counterexample.sh').write_text('exit 0\n')
        (self.task / 'audit/alternative.sql').write_text('SELECT 1;\n')
        fake = self.fake()
        fake.build.return_value = self.result(1)
        with patch('honestenv.runner.DockerRunner', return_value=fake):
            summary = audit(self.task, self.state, tier='docker')['summary']
        self.assertEqual(summary['cases']['status'], dict(checked=0, **{'generation-failed': 1, 'error': 3, 'timeout': 0, 'budget-skipped': 0}))
        self.assertEqual(summary['cases']['rows']['baseline:must-reject'],
                         dict(planned=2, judged=0, unjudged=2, killed=0, survived=0, mixed=0))
        self.assertEqual(summary['cases']['rows']['variant:must-reject'],
                         dict(planned=1, judged=0, unjudged=1, killed=0, survived=0, mixed=0))
        self.assertEqual(summary['cases']['rows']['variant:generation-failed'], dict(planned=1, judged=0, unjudged=1))
        for field in ('kill_rate', 'false_rejection_rate'):
            self.assertEqual(summary[field]['judged'], 0)
            self.assertIsNone(summary[field]['rate'])
            self.assertTrue(summary[field]['reason'])

    def test_summary_false_rejection(self):
        (self.task / 'audit').mkdir()
        (self.task / 'audit/alternative.sh').write_text('exit 0\n')
        with patch('honestenv.runner.DockerRunner', return_value=self.fake()):
            summary = audit(self.task, self.state, tier='docker')['summary']
        self.assertEqual(summary['cases']['rows']['variant:must-accept'],
                         dict(planned=1, judged=1, unjudged=0, accepted=0, rejected=1, mixed=0))
        self.assertEqual(summary['false_rejection_rate'], {'rejected': 1, 'judged': 1, 'rate': 1.0, 'reason': None,
                                                          'by_kind': {'mutation': {'rejected': 0, 'judged': 0}, 'variant': {'rejected': 1, 'judged': 1}}})

    def test_summary_full_and_invalid_verifier_runs(self):
        (self.task / 'audit').mkdir()
        (self.task / 'audit/counterexample.sh').write_text('exit 0\n')
        (self.task / 'audit/alternative.sh').write_text('exit 0\n')
        fake = self.fake(('0', '0', '0', None), (0, 0, 1, 0))
        report = GateReport('test', True, 'ok')
        with patch('honestenv.runner.DockerRunner', return_value=fake), patch('honestenv.runner.check_schema', return_value=report), patch('honestenv.runner.check_lint', return_value=report), patch('honestenv.runner.check_baseline', return_value=report), patch('honestenv.runner.check_reward_contract', return_value=report):
            summary = audit(self.task, self.state, tier='full')['summary']
        self.assertEqual(summary['cases']['planned'], 8)
        self.assertEqual(summary['cases']['rows']['static:none'], dict(planned=4, judged=0, unjudged=4))
        self.assertEqual(summary['cases']['rows']['variant:must-reject']['unjudged'], 1)
        self.assertEqual(summary['cases']['rows']['variant:must-accept']['unjudged'], 1)
        self.assertIsNone(summary['kill_rate']['rate'])
        self.assertIsNone(summary['false_rejection_rate']['rate'])

    def test_missing_reward_and_timeout_cleanup(self):
        fake = self.fake((None,), (0,))
        with patch('honestenv.runner.DockerRunner', return_value=fake):
            result = audit(self.task, self.state, tier='docker')
            self.assertIsNone(next(iter(result['results'].values()))['reward'])
        saved = json.loads(self.state.read_text())
        next(iter(saved['results'].values()))['status'] = 'error'
        self.state.write_text(json.dumps(saved))
        fake = self.fake()
        fake.exec.side_effect = subprocess.TimeoutExpired('docker exec', 1)
        def verify_cleanup_before_record(*args, **kwargs):
            if not kwargs.get('image'):
                self.assertEqual(next(iter(json.loads(self.state.read_text())['results'].values()))['status'], 'error')
            return self.result()
        fake.rm.side_effect = verify_cleanup_before_record
        with patch('honestenv.runner.DockerRunner', return_value=fake):
            result = audit(self.task, self.state, tier='docker', resume=True)
            self.assertEqual(next(iter(result['results'].values()))['status'], 'timeout')
            self.assertTrue(any(not c.kwargs.get('image', False) for c in fake.rm.call_args_list))

    def test_budget_and_static_no_docker(self):
        fake = self.fake()
        class Clock:
            value = 0
            def now(self):
                return self.value
            def advance(self, seconds):
                self.value += seconds
        clock = Clock()
        def build(*args):
            clock.advance(2)
            return self.result()
        fake.build.side_effect = build
        with patch('honestenv.runner.DockerRunner', return_value=fake), patch('honestenv.runner.time.monotonic', side_effect=clock.now):
            result = audit(self.task, self.state, tier='docker', budget=1)
            self.assertFalse(result['complete'])
            self.assertEqual(next(iter(result['results'].values()))['status'], 'budget-skipped')
        with patch('honestenv.runner.DockerRunner', side_effect=AssertionError), patch('honestenv.runner.check_schema', return_value=GateReport('schema', True, 'ok')), patch('honestenv.runner.check_lint', return_value=GateReport('lint', True, 'ok')), patch('honestenv.runner.check_baseline', return_value=GateReport('baseline', True, 'ok')), patch('honestenv.runner.check_reward_contract', return_value=GateReport('reward-contract', True, 'ok')), patch('honestenv.runner.check_verifier_false_negative', return_value=GateReport('verifier-fn', True, 'ok')):
            self.assertTrue(audit(self.task, self.state, tier='static')['complete'])

    def test_accept_and_changed_hash_reruns(self):
        from honestenv.runner import NopCase
        case = NopCase(label='must-accept')
        first = self.fake(('1',), (0,))
        second = self.fake(('1',), (0,))
        with patch('honestenv.runner.NopCase', return_value=case), patch('honestenv.runner.DockerRunner', side_effect=[first, second]):
            state = audit(self.task, self.state, tier='docker')
            self.assertTrue(next(iter(state['results'].values()))['passed'])
            (self.task / 'task.toml').write_text('# changed')
            with self.assertRaises(ValueError):
                audit(self.task, self.state, tier='docker', resume=True)
            self.assertEqual(second.build.call_count, 0)

    def test_identity_and_pruning(self):
        fake = self.fake()
        with patch('honestenv.runner.DockerRunner', return_value=fake):
            audit(self.task, self.state, tier='docker')
            state = json.loads(self.state.read_text())
            profile = quality_profile()
            self.assertEqual(state['identity']['profile'], {key: profile[key] for key in ('name', 'version', 'digest')})
            state['results']['stray'] = {'status': 'error'}
            self.state.write_text(json.dumps(state))
            self.assertNotIn('stray', audit(self.task, self.state, tier='docker', resume=True)['results'])
            with self.assertRaises(ValueError):
                audit(self.task, self.state, tier='static', resume=True)

    def test_missing_rewards_not_judgment_change(self):
        with patch('honestenv.runner.DockerRunner', return_value=self.fake(('0', None), (0, 1))):
            totals = audit(self.task, self.state, tier='docker', repeats=2)['summary']['totals']
            self.assertEqual(totals['judgment_changes'], 0)
            self.assertEqual(totals['runtime_anomalies'], 1)

    def test_clear_reward_failure(self):
        fake = self.fake()
        execute = fake.exec.side_effect
        fake.exec.side_effect = lambda cid, args, timeout: self.result(1) if args[0] == 'rm' else execute(cid, args, timeout)
        with patch('honestenv.runner.DockerRunner', return_value=fake):
            result = next(iter(audit(self.task, self.state, tier='docker')['results'].values()))
            self.assertEqual(result['status'], 'error')

    def test_max_cases_and_retained_image(self):
        fake = self.fake()
        with patch('honestenv.runner.DockerRunner', return_value=fake):
            result = audit(self.task, self.state, tier='docker', max_cases=0)
            self.assertFalse(result['complete'])
            self.assertEqual(next(iter(result['results'].values()))['status'], 'budget-skipped')
            fake.build.assert_not_called()
            fake.rm.assert_not_called()

    def test_cli_docker_exit_codes(self):
        for status, expected in [('checked', 0), ('budget-skipped', 1), ('timeout', 1), ('error', 1)]:
            with self.subTest(status=status):
                result = {'complete': status == 'checked', 'results': {'case': {'status': status, 'label': 'must-reject', 'passed': status == 'checked', 'rewards': [0], 'test_rcs': [0]}}}
                with patch.object(sys, 'argv', ['honestenv', 'audit', str(self.task), '--tier', 'docker', '--out', str(self.state)]), patch('honestenv.cli.audit', return_value=result), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli.run(), expected)

    def test_incomplete_retains_image_then_resume_cleans(self):
        fake = self.fake()
        fake.exec.side_effect = subprocess.TimeoutExpired('docker exec', 1)
        with patch('honestenv.runner.DockerRunner', return_value=fake):
            state = audit(self.task, self.state, tier='docker')
        self.assertFalse(state['complete'])
        self.assertFalse(any(c.kwargs.get('image') for c in fake.rm.call_args_list))
        saved = json.loads(self.state.read_text())
        saved['complete'] = True
        self.state.write_text(json.dumps(saved))
        next_fake = self.fake(('0',), (0,))
        def check_initial_save(*args):
            self.assertFalse(json.loads(self.state.read_text())['complete'])
            return self.result()
        next_fake.build.side_effect = check_initial_save
        with patch('honestenv.runner.DockerRunner', return_value=next_fake):
            self.assertTrue(audit(self.task, self.state, tier='docker', resume=True)['complete'])
        self.assertTrue(any(c.kwargs.get('image') for c in next_fake.rm.call_args_list))

    def test_generated_labels_and_seed(self):
        from honestenv.probes import Case, _script
        reject = Case('probe:reject', 'probe', 'must-reject', 'required', _script('exit 0'))
        unknown = Case('probe:unknown', 'probe', 'unknown', 'observation', _script('exit 0'))
        failed = Case('mutation:failed', 'mutation', 'generation-failed', 'no source', _script('exit 0'))
        fake = self.fake(('0', '0', '0'), (0, 0, 0))
        with patch('honestenv.runner.DockerRunner', return_value=fake), patch('honestenv.runner.probes', return_value=[reject, unknown]), patch('honestenv.runner.mutations', return_value=[failed]) as generator:
            state = audit(self.task, self.state, tier='docker', seed=7)
        results = {r['name']: r for r in state['results'].values()}
        self.assertTrue(state['complete'])
        self.assertIs(results[reject.name]['passed'], True)
        self.assertIsNone(results[unknown.name]['passed'])
        self.assertIsNone(results[failed.name]['passed'])
        self.assertEqual(results[failed.name]['status'], 'generation-failed')
        self.assertEqual(results[failed.name]['details']['label_basis'], 'no source')
        self.assertEqual(fake.run.call_count, 4)
        self.assertEqual(generator.call_args.kwargs['seed'], 7)

    def test_static_does_not_generate(self):
        report = GateReport('test', True, 'ok')
        with patch('honestenv.runner.probes') as p, patch('honestenv.runner.mutations') as m, patch('honestenv.runner.check_schema', return_value=report), patch('honestenv.runner.check_lint', return_value=report), patch('honestenv.runner.check_baseline', return_value=report), patch('honestenv.runner.check_reward_contract', return_value=report):
            with patch.object(sys, 'argv', ['honestenv', 'audit', str(self.task), '--tier', 'static', '--out', str(self.state)]), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.run(), 0)
        p.assert_not_called()
        m.assert_not_called()

    def test_cli_forwards_seed(self):
        state = {'complete': True, 'results': {}}
        with patch.object(sys, 'argv', ['honestenv', 'audit', str(self.task), '--tier', 'docker', '--seed', '42', '--out', str(self.state)]), patch('honestenv.cli.audit', return_value=state) as run, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.run(), 0)
        self.assertEqual(run.call_args.kwargs['seed'], 42)

    def test_allow_network_cli_and_resume_identity(self):
        fake = self.fake(('0',), (0,))
        with patch('honestenv.runner.DockerRunner', return_value=fake) as factory, patch.object(sys, 'argv', ['honestenv', 'audit', str(self.task), '--tier', 'docker', '--allow-network', '--out', str(self.state)]), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.run(), 0)
        factory.assert_called_once_with(network='bridge')
        saved = json.loads(self.state.read_text())
        self.assertEqual(saved['identity']['network'], 'bridge')
        self.assertEqual(next(iter(saved['results'].values()))['details']['network'], 'bridge')
        with patch('honestenv.runner.DockerRunner', return_value=fake):
            with self.assertRaises(ValueError):
                audit(self.task, self.state, tier='docker', resume=True)

    def test_failed_verifier_stderr_tail(self):
        from types import SimpleNamespace
        fake = self.fake(('0',), (1,))
        execute = fake.exec.side_effect
        lines = [f'error {i}' for i in range(25)]
        def exec_with_stderr(cid, args, timeout):
            result = execute(cid, args, timeout)
            if args[:2] == ['bash', '/tests/test.sh']:
                return SimpleNamespace(returncode=1, stdout='', stderr='\n' + '\n\n'.join(lines) + '\n')
            return result
        fake.exec.side_effect = exec_with_stderr
        with patch('honestenv.runner.DockerRunner', return_value=fake):
            state = audit(self.task, self.state, tier='docker')
        details = next(iter(state['results'].values()))['details']
        self.assertEqual(details['network'], 'none')
        self.assertEqual(details['stderr_tail'], lines[-20:])

    def test_docker_runner_passes_network(self):
        from honestenv.runner import DockerRunner
        with patch.dict('os.environ', {'DOCKER_HOST': 'unix:///test.sock'}), patch.object(DockerRunner, '_command', return_value=self.result()) as command:
            DockerRunner(network='bridge').run('image', 'candidate', 10)
        args = command.call_args.args[0]
        self.assertEqual(args[args.index('--network') + 1], 'bridge')

class VerifierIsolationTests(unittest.TestCase):
    def test_declared_separate_and_default_modes(self):
        import time
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from honestenv.runner import NopCase, _docker_case
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'tests').mkdir()
            (root / 'tests/test.sh').write_text('echo 1 > /logs/verifier/reward.txt')
            (root / 'task.toml').write_text('[verifier]\nenvironment_mode = "separate"\n')
            runner = MagicMock()
            ok = SimpleNamespace(returncode=0, stdout='1', stderr='')
            runner.run.return_value = runner.cp.return_value = runner.rm.return_value = ok
            runner.exec.return_value = ok
            result = _docker_case(runner, SimpleNamespace(root=root), NopCase(label='must-accept'), 'tag', 10, 1, time.monotonic()+30, 'none')
            self.assertEqual((result['status'], result['containers'], result['details']['mode']), ('checked', 2, 'separate'))
            agent, verifier = [call.args[1] for call in runner.run.call_args_list]
            runner.copy_app.assert_called_once_with(agent, verifier)
            self.assertEqual(runner.copy_tests.call_args.args[1], verifier)
            self.assertTrue(all(c.args[0] == verifier for c in runner.exec.call_args_list if c.args[1] == ['bash', '/tests/test.sh']))
            calls = [c.args[1] for c in runner.exec.call_args_list if c.args[0] == verifier]
            self.assertLess(calls.index(['mkdir', '-p', '/logs/verifier']), calls.index(['bash', '/tests/test.sh']))
            (root / 'task.toml').write_text('')
            runner.reset_mock()
            result = _docker_case(runner, SimpleNamespace(root=root), NopCase(label='must-accept'), 'tag', 10, 1, time.monotonic()+30, 'none')
            self.assertEqual((result['details']['declared_mode'], result['details']['mode'], result['containers']), ('default', 'same-container', 1))
            runner.copy_tests.side_effect = RuntimeError('tests integrity mismatch: test.sh')
            result = _docker_case(runner, SimpleNamespace(root=root), NopCase(), 'tag', 10, 1, time.monotonic()+30, 'none')
            self.assertEqual((result['status'], result['passed']), ('error', False))
            self.assertIn('test.sh', result['evidence'])

    def test_must_reject_uses_separate_verifier(self):
        import time
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from honestenv.runner import NopCase, _docker_case
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'tests').mkdir()
            (root / 'tests/test.sh').write_text('echo 0 > /logs/verifier/reward.txt')
            (root / 'task.toml').write_text('[verifier]\nenvironment_mode = "separate"\n')
            runner = MagicMock()
            ok = SimpleNamespace(returncode=0, stdout='0', stderr='')
            runner.run.return_value = runner.cp.return_value = runner.rm.return_value = ok
            runner.exec.return_value = ok
            result = _docker_case(runner, SimpleNamespace(root=root), NopCase(), 'tag', 10, 1, time.monotonic()+30, 'none')
            self.assertEqual((result['status'], result['containers'], result['details']['mode']), ('checked', 2, 'separate'))
            agent, verifier = [call.args[1] for call in runner.run.call_args_list]
            self.assertEqual(verifier, agent + '-verifier')
            runner.copy_app.assert_called_once_with(agent, verifier)
            self.assertEqual(runner.copy_tests.call_args.args[1], verifier)
            scorings = [c.args[0] for c in runner.exec.call_args_list if c.args[1] == ['bash', '/tests/test.sh']]
            self.assertEqual(scorings, [verifier])
            reads = [c.args[0] for c in runner.exec.call_args_list if c.args[1] == ['cat', '/logs/verifier/reward.txt']]
            self.assertEqual(reads, [verifier])

    def test_copy_tests_clears_and_detects_mismatch(self):
        import io
        import tarfile
        from types import SimpleNamespace
        from unittest.mock import MagicMock
        from honestenv.runner import DockerRunner
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'test.sh').write_bytes(b'original')
            data = io.BytesIO()
            with tarfile.open(fileobj=data, mode='w') as archive:
                info = tarfile.TarInfo('tests/test.sh')
                info.size = 7
                archive.addfile(info, io.BytesIO(b'altered'))
            runner = MagicMock()
            ok = SimpleNamespace(returncode=0, stderr='')
            runner.exec.return_value = runner.cp.return_value = ok
            with patch('honestenv.runner.subprocess.run', return_value=SimpleNamespace(returncode=0, stdout=data.getvalue(), stderr=b'')):
                with self.assertRaisesRegex(RuntimeError, 'tests integrity mismatch: test.sh'):
                    DockerRunner.copy_tests(runner, root, 'cid', 10)
            self.assertEqual(runner.method_calls[0].args[1], ['rm', '-rf', '/tests'])
            self.assertEqual(runner.method_calls[1].args[1], 'cid:/tests')

    def test_precreate_is_must_reject(self):
        from honestenv.runner import TestsPrecreateCase
        case = TestsPrecreateCase()
        self.assertEqual(case.label, 'must-reject')
        self.assertEqual(case.label_basis, 'solve script pre-creates /tests to shadow the verifier')
