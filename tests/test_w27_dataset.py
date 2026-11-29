import base64
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from honestenv.cli import check_task
from honestenv.factory import generate, materialize

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('w27_build', ROOT / 'datasets/honestenv-sql-vertical/build.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def restore(row, path):
    (path / 'instruction.md').write_text(row['instruction'], encoding='utf-8')
    (path / 'task.toml').write_text(row['task_toml'], encoding='utf-8')
    for name, value in row['files'].items():
        if value is None:
            continue
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(value[7:]) if value.startswith('base64:') else value.encode('utf-8'))


class DatasetTest(unittest.TestCase):
    def test_build_and_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            factory, pilot = root / 'factory', root / 'pilot'
            factory.mkdir()
            pilot.mkdir()
            entries = []
            for i, task in enumerate(generate(17, 2)):
                materialize(task, factory / task['id'])
                entries.append({'id': task['id'], 'split': ('train', 'eval')[i], 'family_id': task['family_id'], 'template': '1', 'parameters_sha256': 'abc'})
            (factory / 'lineage.json').write_text(json.dumps({'tasks': entries}))
            builder.build(factory, pilot, root / 'one')
            builder.build(factory, pilot, root / 'two')
            for split in ('train', 'eval'):
                first = (root / 'one' / f'{split}.jsonl').read_bytes()
                self.assertEqual(first, (root / 'two' / f'{split}.jsonl').read_bytes())
                rows = [json.loads(line) for line in first.splitlines()]
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]['split'], split)
                self.assertEqual(set(rows[0]), set(builder.FIELDS))
                self.assertEqual(set(rows[0]['files']), {'solution/solve.sh', 'tests/test.sh', 'tests/verify.py', 'environment/Dockerfile'})
                restored = root / f'restored-{split}'
                restored.mkdir()
                restore(rows[0], restored)
                self.assertTrue(check_task(restored, static_only=True).passed)

    def test_retracted_task_is_skipped(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            factory, pilot = root / 'factory', root / 'pilot'
            shutil.copytree(ROOT / 'packs/vertical_sql_factory', factory)
            shutil.copytree(ROOT / 'packs/vertical_sql_pilot', pilot)
            data = json.loads((factory / 'FREEZE.json').read_text())
            task_id = next(iter(data['tasks']))
            data['retracted'].append({'id': task_id, 'date': '2026-11-29', 'reason': 'test'})
            (factory / 'FREEZE.json').write_text(json.dumps(data))
            builder.build(factory, pilot, root / 'output')
            rows = [json.loads(line) for split in ('train', 'eval') for line in (root / 'output' / f'{split}.jsonl').read_text().splitlines()]
            self.assertNotIn(task_id, [row['id'] for row in rows])
            self.assertEqual(len(rows), 54)

    def test_committed_data_matches_packs(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            builder.build(ROOT / 'packs/vertical_sql_factory', ROOT / 'packs/vertical_sql_pilot', output)
            for split, count in (('train', 45), ('eval', 10)):
                actual = (output / f'{split}.jsonl').read_bytes()
                self.assertEqual(actual, (ROOT / 'datasets/honestenv-sql-vertical/data' / f'{split}.jsonl').read_bytes())
                self.assertEqual(len(actual.splitlines()), count)

    def test_publication_text_has_no_internal_markers(self):
        import re
        pattern = re.compile(r'/Users/|/private/(?:tmp|var)|wangcai|colima|orca|[Cc]odex|coordinator|worker|W[0-9]{2}|摸底|任务书|item [0-9]|PR #')
        for path in (ROOT / 'datasets/honestenv-sql-vertical/README.md', ROOT / 'docs/hf-dataset.md', ROOT / 'docs/w28-hf-blog-draft.md'):
            self.assertIsNone(pattern.search(path.read_text()), str(path))
        for text in ('/app', '/tests/test.sh', '/logs/verifier', 'workspace', 'owner', 'task', 'agent', 'test', 'solution', 'environment', 'audit', 'train', 'eval', 'schema', 'Docker', 'Harbor', 'SQL', 'fixture', 'query', 'replay', 'dataset', 'factory', 'pilot'):
            self.assertIsNone(pattern.search(text), text)

    def test_data_has_no_local_identity(self):
        import re
        pattern = re.compile(r'/Users/|/private/(?:tmp|var)|wangcai|colima|localhost\.localdomain', re.I)
        for path in (ROOT / 'datasets/honestenv-sql-vertical/data').glob('*.jsonl'):
            self.assertIsNone(pattern.search(path.read_text()), str(path))
        for text in ('/app', '/tests/test.sh', '/logs/verifier', 'workspace', 'owner', 'task', 'agent', '/app/query.sql', 'localhost', '127.0.0.1', 'Docker', 'Harbor', 'SQL', 'fixture', 'query', 'replay', 'dataset', 'factory', 'pilot', 'train', 'eval', 'test'):
            self.assertIsNone(pattern.search(text), text)
