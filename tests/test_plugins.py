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


class PluginTests(unittest.TestCase):
    def setUp(self):
        fixture = test_audit.DockerAuditTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.task, self.state = fixture.task, fixture.state
        self.runner = patch('honestenv.runner.DockerRunner', return_value=fixture.fake())
        self.runner.start()
        self.addCleanup(self.runner.stop)

    def audit(self, *specs, **kwargs):
        return audit(self.task, self.state, tier='docker', plugins=specs, **kwargs)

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

    def test_missing_module_and_attribute(self):
        for spec, prefix in (('nope_missing', 'ModuleNotFoundError:'), ('example_audit_plugin:nope', 'AttributeError:')):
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
                     ([replace(case, details={'value': object()})], 'JSON-serializable')]
        for prefix in ('probe', 'mutation', 'variant', 'baseline', 'nop', 'tests-precreate'):
            negatives.extend([([replace(case, name=prefix + '-custom')], 'reserved name'),
                              ([replace(case, kind=prefix + '-custom')], 'reserved kind')])
        for items, message in negatives:
            with self.subTest(message=message, items=items):
                problems = check_cases(items)
                self.assertEqual(len(problems), 1)
                self.assertIn(message, problems[0])
