import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv import cli
from honestenv.freeze import digest_json
from honestenv.mutations import mutations
from honestenv.package import load
from honestenv.probes import probes
from honestenv.profile import quality_profile
from honestenv.runner import NopCase, TestsPrecreateCase, audit
from honestenv.types import GateReport


class ProfileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.profile = quality_profile()

    def test_digest(self):
        self.assertEqual(self.profile['name'], 'honestenv-core')
        self.assertEqual(self.profile['version'], 2)
        profile = copy.deepcopy(self.profile)
        digest = profile.pop('digest')
        self.assertRegex(digest, r'^[0-9a-f]{64}$')
        self.assertEqual(digest, digest_json(profile))
        for names in [profile['checks']['static'], *profile['checks']['docker'].values()]:
            for i, name in enumerate(names):
                with self.subTest(name=name):
                    names[i] = name + '-changed'
                    self.assertNotEqual(digest_json(profile), digest)
                    names[i] = name

    def test_static_names(self):
        task = self.root / 'task'
        task.mkdir()
        (task / 'task.toml').write_text('')
        calls = []

        def check(name):
            def run(*args, **kwargs):
                calls.append(name)
                return GateReport(name, True, 'ok')
            return run

        with patch('honestenv.runner.check_schema', side_effect=check('schema')), \
                patch('honestenv.runner.check_lint', side_effect=check('lint')), \
                patch('honestenv.runner.check_baseline', side_effect=check('baseline')), \
                patch('honestenv.runner.check_reward_contract', side_effect=check('reward-contract')), \
                patch('honestenv.runner.check_verifier_false_negative', side_effect=check('verifier-fn')):
            state = audit(task, self.root / 'state.json', workers=1)
        self.assertTrue(state['complete'])
        self.assertEqual(self.profile['checks']['static'] + ['reward-contract', 'verifier-fn'], calls)

    def test_docker_baseline(self):
        self.assertEqual(self.profile['checks']['docker']['baseline'],
                         sorted([NopCase().name, TestsPrecreateCase().name]))

    def test_probe_stems(self):
        for directory in ('tests', 'solution'):
            (self.root / directory).mkdir()
        (self.root / 'task.toml').write_text('artifacts = ["/app/out"]\n[environment]\nnetwork_mode = "no-network"\n')
        (self.root / 'instruction.md').write_text('Create /app/out.\n')
        (self.root / 'solution/solve.sh').write_text('echo correct > /app/out\n')
        (self.root / 'tests/test.sh').write_text('#!/bin/sh\ncat /app/out\n')
        (self.root / 'tests/test_value.py').write_text('from pathlib import Path\nassert Path("/app/out").read_text() == "hello\\n"\n')
        self.assertEqual({c.name.split(':')[1] for c in probes(load(self.root))},
                         set(self.profile['checks']['docker']['probes']))

    def test_mutation_stems(self):
        for directory in ('tests', 'solution', 'environment'):
            (self.root / directory).mkdir()
        (self.root / 'task.toml').write_text('schema_version = "1.4"\nartifacts = ["/app/out"]\n')
        (self.root / 'instruction.md').write_text('Fix /app/out.\n')
        (self.root / 'tests/test.sh').write_text('#!/bin/sh\n')
        (self.root / 'solution/solve.sh').write_text('#!/bin/bash\npython3 -c "print(1 < 2)"\nSELECT x FROM t GROUP BY x HAVING count(*) > 1 ORDER BY x;\n')
        (self.root / 'environment/out').write_text('old')
        # List case families, not generation-failed sentinel names: failures are labels, not checks.
        stems = {c.name.split(':')[1] for c in mutations(load(self.root))}
        self.assertNotIn('generation-failed', stems)
        self.assertEqual(stems, set(self.profile['checks']['docker']['mutations']))

    def test_cli(self):
        for flags in ([], ['--digest']):
            with self.subTest(flags=flags), patch.object(sys, 'argv', ['honestenv', 'profile', *flags]), \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(cli.run(), 0)
            if flags:
                self.assertEqual(output.getvalue(), self.profile['digest'] + '\n')
            else:
                self.assertEqual(json.loads(output.getvalue()), self.profile)
