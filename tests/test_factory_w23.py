import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from honestenv.factory import generate, lineage_check, materialize


class ExtraSourceTests(unittest.TestCase):
    def test_generation_and_ranges(self):
        for source in ('text-log-v1', 'csv-transform-v1'):
            specs = list(generate(23, 40, source))
            self.assertEqual(specs, list(generate(23, 40, source)))
            self.assertEqual(len({s['structure'] for s in specs}), 40)
            for spec in specs:
                p = spec['parameters']
                self.assertTrue(5000 <= p['size'] <= 6000)
                self.assertTrue(2 <= p['k'] <= 15)
                self.assertTrue(0 <= p['start'] < p['start'] + p['duration'] <= 60)
                self.assertTrue(100 <= p['threshold'] <= 5000)

    def test_materialized_syntax(self):
        with tempfile.TemporaryDirectory() as tmp:
            for source in ('text-log-v1', 'csv-transform-v1'):
                specs = list(generate(23, 40, source))
                for template in ('0-', '1-'):
                    root = materialize(next(s for s in specs if s['structure'].startswith(template)), Path(tmp) / source / template)
                    for name in ('task.toml', 'instruction.md', 'environment/Dockerfile', 'environment/generate.py', 'solution/solve.sh', 'tests/test.sh', 'tests/verify.py'):
                        self.assertTrue((root / name).is_file(), name)
                    for name in ('environment/generate.py', 'tests/verify.py'):
                        compile((root / name).read_text(), name, 'exec')
                    for name in ('solution/solve.sh', 'tests/test.sh'):
                        subprocess.run(['sh', '-n', str(root / name)], check=True)

    def test_default_matches_sql_lineage(self):
        manifest = json.loads(Path('packs/vertical_sql_factory/lineage.json').read_text())
        expected = [(t['id'], t['structure']) for t in manifest['tasks']]
        self.assertEqual([(s['id'], s['structure']) for s in generate(17, 50)], expected)

    def test_lineage_cross_split_family(self):
        manifest = json.loads(Path('packs/vertical_sql_factory/lineage.json').read_text())
        manifest['tasks'][1]['family_id'] = manifest['tasks'][0]['family_id']
        manifest['tasks'][1]['split'] = 'eval' if manifest['tasks'][0]['split'] == 'train' else 'train'
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, 'lineage.json').write_text(json.dumps(manifest))
            self.assertTrue(any('family_id' in v for v in lineage_check(tmp)['violations']))
