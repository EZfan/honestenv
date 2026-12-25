import contextlib
import hashlib
import inspect
import io
import json
import sys
import unittest
from dataclasses import fields, replace
from unittest.mock import patch

import example_audit_plugin as example
import test_audit
from honestenv import __version__
from honestenv import cli
from honestenv.package import load
from honestenv.plugins import CONTRACT_VERSION, Case, check_cases, run_case
from honestenv.profile import profile_identity
from honestenv.runner import audit
from honestenv.types import GateReport


class PluginTests(unittest.TestCase):
    def setUp(self):
        fixture = test_audit.DockerAuditTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.task, self.state = fixture.task, fixture.state
        self.runner = patch('honestenv.runner.DockerRunner', return_value=fixture.fake())
        self.fake_runner = self.runner.start().return_value
        self.addCleanup(self.runner.stop)

    def audit(self, *specs, tier='docker', **kwargs):
        return audit(self.task, self.state, tier=tier, plugins=specs, **kwargs)

    def cli(self, *args):
        argv = ['honestenv', 'audit', str(self.task), '--tier', 'docker', '--out', str(self.state), *args]
        with patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as stderr:
            return cli.run(), stderr.getvalue()

    def assert_plugin_error(self, result, spec, evidence):
        errors = [row for row in result['results'].values() if row['status'] == 'error']
        self.assertEqual(len(errors), 1)
        row = errors[0]
        self.assertEqual(row['name'], 'plugin:' + spec)
        self.assertTrue(row['evidence'].startswith(evidence), row)
        self.assertEqual(row['details'], {'plugin': spec, 'network': 'none'})
        self.assertEqual(row['content_hash'], load(self.task).content_hash)
        self.assertFalse(result['complete'])
        self.assertEqual(result['summary']['cases']['status']['error'], 1)
        self.assertIn('plugin:unknown', result['summary']['cases']['rows'])

    def test_case_result_and_summary(self):
        result = self.audit('example_audit_plugin')
        row = result['results'][f'{self.task.resolve()}:my-check']
        self.assertEqual((row['kind'], row['status']), ('plugin', 'checked'))
        self.assertEqual(result['summary']['cases']['rows']['plugin:unknown'], dict(planned=1, judged=1, unjudged=0))
        self.assertEqual(result['summary']['kill_rate']['judged'], 0)
        self.assertTrue(result['complete'])

    def test_raising_plugin_and_cli(self):
        spec = 'example_audit_plugin:raising'
        self.assert_plugin_error(self.audit(spec), spec, 'KeyError:')
        self.assertEqual(self.cli('--plugin', spec), (1, ''))

    def test_malformed_cases(self):
        for attribute in ('malformed_details', 'missing_name'):
            with self.subTest(attribute=attribute):
                spec = f'example_audit_plugin:{attribute}'
                self.assert_plugin_error(self.audit(spec), spec, 'ValueError:')

    def test_nop_collision(self):
        key = f'{self.task.resolve()}:nop'
        old = self.audit()['results'][key]
        spec = 'example_audit_plugin:collision'
        result = self.audit(spec)
        self.assert_plugin_error(result, spec, 'ValueError: name already reserved: nop')
        row = result['results'][key]
        self.assertEqual({k: row[k] for k in ('name', 'kind', 'label', 'passed', 'reward', 'status')},
                         {k: old[k] for k in ('name', 'kind', 'label', 'passed', 'reward', 'status')})

    def test_static_tiers_reject_plugins(self):
        for tier in ('static', 'fast'):
            with self.subTest(tier=tier):
                code, stderr = self.cli('--plugin', 'example_audit_plugin', '--tier', tier)
                self.assertEqual(code, 2)
                self.assertIn('plugins require the docker or full tier', stderr)
                self.assertFalse(self.state.exists())

    def test_static_name_collision(self):
        report = GateReport('test', True, 'ok')
        with patch.multiple(
            'honestenv.runner',
            check_schema=lambda *a, **k: report,
            check_lint=lambda *a, **k: report,
            check_baseline=lambda *a, **k: report,
            check_reward_contract=lambda *a, **k: report,
        ):
            keys = [
                f'{self.task.resolve()}:static:{name}'
                for name in ('schema', 'lint', 'baseline', 'reward-contract', 'verifier-fn')
            ]
            old = self.audit(tier='full')['results']
            spec = 'example_audit_plugin:static_collision'
            result = self.audit(spec, tier='full')
            self.assert_plugin_error(result, spec, 'ValueError: name already reserved: static:baseline, static:lint, static:schema')
            self.assertEqual({key: result['results'][key] for key in keys}, {key: old[key] for key in keys})

    def test_cross_plugin_collision(self):
        first, second = 'example_audit_plugin', 'example_audit_plugin:cases'
        result = self.audit(first, second)
        self.assert_plugin_error(result, second, 'ValueError: name already reserved: my-check')
        self.assertEqual(result['results'][f'{self.task.resolve()}:my-check']['status'], 'checked')

    def test_plugin_label_declaration(self):
        labels = self.task / 'audit/labels.toml'
        labels.parent.mkdir()
        labels.write_text('[[label]]\ncase = "my-check"\nlabel = "must-reject"\n'
                          'status = "confirmed"\nbasis = "test declaration"\n'
                          'confirmed_by = "test"\nconfirmed_on = "2026-01-01"\n')
        result = self.audit('example_audit_plugin')
        row = result['results'][f'{self.task.resolve()}:my-check']
        self.assertEqual(row['label'], 'must-reject')
        self.assertTrue(row['passed'])
        self.assertIn('plugin:must-reject', result['summary']['cases']['rows'])
        self.assertEqual(result['summary']['kill_rate']['judged'], 0)
        labels.write_text(labels.read_text().replace('must-reject', 'must-accept'))
        result = self.audit('example_audit_plugin')
        self.assertEqual(result['summary']['false_rejection_rate']['by_kind']['plugin'],
                         {'rejected': 1, 'judged': 1})

    def test_missing_module_and_attribute(self):
        for spec, prefix in (('nope_missing', 'ModuleNotFoundError:'), ('example_audit_plugin:nope', 'AttributeError:'),
                             ('example_audit_plugin:', 'AttributeError:'), ('example_audit_plugin:cases:extra', 'AttributeError:')):
            with self.subTest(spec=spec):
                self.assert_plugin_error(self.audit(spec), spec, prefix)

    def test_identity_and_resume(self):
        package = load(self.task)
        identity = dict(tasks={str(package.root): package.content_hash}, tier='docker', version=__version__,
                        plan_version='4-fresh-verifier-each-case', seed=0, network='none', profile=profile_identity())
        result = self.audit()
        self.assertEqual(result['identity'], identity)
        self.assertEqual(result['cache_key'], hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest())
        spec = 'example_audit_plugin'
        code, stderr = self.cli('--plugin', spec, '--resume')
        self.assertEqual(code, 2)
        self.assertIn('resume state does not match task and plan', stderr)
        identity['plugins'] = [[spec, 1]]
        result = self.audit(spec)
        self.assertEqual(result['identity'], identity)
        self.assertEqual(result['cache_key'], hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest())

    def test_repeatable_specs(self):
        specs = ('example_audit_plugin.py', 'example_audit_plugin:raising')
        self.assertEqual(self.cli('--plugin', specs[0], '--plugin', specs[1]), (1, ''))
        result = json.loads(self.state.read_text())
        self.assertEqual(result['identity']['plugins'], [[spec, 1] for spec in specs])
        self.assertIn(f'{self.task.resolve()}:my-check', result['results'])
        self.assert_plugin_error(result, specs[1], 'KeyError:')

        spec = 'example_audit_plugin'
        self.assertEqual(self.cli('--plugin', spec, '--plugin', spec), (1, ''))
        result = json.loads(self.state.read_text())
        self.assertEqual(result['identity']['plugins'], [[spec, 1], [spec, 1]])
        self.assert_plugin_error(result, spec, 'ValueError: name already reserved:')

    def assert_case_summary(self, result, status):
        row = result['results'][f'{self.task.resolve()}:my-check']
        self.assertEqual((row['kind'], row['status']), ('plugin', status))
        rows = result['summary']['cases']['rows']
        self.assertEqual(rows['plugin:unknown'], dict(planned=1, judged=0, unjudged=1))
        self.assertNotIn('my-check:unknown', rows)

    def test_budget_skipped_case_kind(self):
        planned = self.audit('example_audit_plugin')['summary']['cases']['planned']
        result = self.audit('example_audit_plugin', max_cases=planned - 1)
        self.assert_case_summary(result, 'budget-skipped')
        with patch('honestenv.runner.time.monotonic', side_effect=[0, 2, 2]):
            result = self.audit('example_audit_plugin', budget=1)
        self.assert_case_summary(result, 'budget-skipped')

    def test_error_case_kind(self):
        result = self.audit('example_audit_plugin:failing_setup')
        self.assert_case_summary(result, 'error')
        self.assertIn('setup failed', result['results'][f'{self.task.resolve()}:my-check']['evidence'])
        self.fake_runner.build.side_effect = RuntimeError('build failed')
        result = self.audit('example_audit_plugin')
        self.assert_case_summary(result, 'error')
        self.assertIn('build failed', result['results'][f'{self.task.resolve()}:my-check']['evidence'])

    def test_contract_surface(self):
        self.assertEqual(CONTRACT_VERSION, 1)
        self.assertEqual(tuple(inspect.signature(run_case).parameters),
                         ('runner', 'package', 'case', 'tag', 'timeout', 'repeats', 'deadline', 'network'))
        self.assertEqual(tuple(field.name for field in fields(Case)), ('name', 'kind', 'label', 'label_basis', 'setup', 'details'))

    def test_validation_rules(self):
        case = example.cases(None)[0]
        self.assertEqual(check_cases([case]), [])
        for label in ('must-accept', 'must-reject', 'generation-failed', 'unknown'):
            self.assertEqual(check_cases([replace(case, label=label)]), [])
        negatives = [([object()], 'Case'), ([replace(case, name='')], 'name'),
                     ([replace(case, name=5)], 'name'), ([replace(case, kind='')], 'kind'),
                     ([replace(case, kind='custom:kind')], 'kind'), ([replace(case, kind=3)], 'kind'),
                     ([replace(case, label='invalid')], 'label'), ([replace(case, setup=None)], 'setup'),
                     ([replace(case, details=5)], 'details'), ([case, case], 'duplicate name'),
                     ([replace(case, label_basis=5)], 'label_basis'),
                     ([replace(case, details={'value': object()})], 'JSON-serializable'),
                     ([replace(case, name='plugin:custom')], 'reserved name')]
        for prefix in ('probe', 'mutation', 'variant', 'baseline', 'nop', 'tests-precreate'):
            negatives.extend([([replace(case, name=prefix + '-custom')], 'reserved name'),
                              ([replace(case, kind=prefix + '-custom')], 'reserved kind')])
        for items, message in negatives:
            with self.subTest(message=message, items=items):
                problems = check_cases(items)
                self.assertEqual(len(problems), 1)
                self.assertIn(message, problems[0])
