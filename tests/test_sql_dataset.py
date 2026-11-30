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
spec = importlib.util.spec_from_file_location('dataset_build', ROOT / 'datasets/honestenv-sql-vertical/build.py')
builder = importlib.util.module_from_spec(spec)
previous_bytecode_setting = sys.dont_write_bytecode
sys.dont_write_bytecode = True
try:
    spec.loader.exec_module(builder)
finally:
    sys.dont_write_bytecode = previous_bytecode_setting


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
        pattern = re.compile(r"\x2fUsers\x2f|\x2fhome\x2f[^/\s]+|\x2fprivate\x2f(?:tmp|var)\x2f|\x2fvar\x2ffolders\x2f|wang\x63ai2|unix:///[^\s]*?/(?:docker|podman)\.sock|coli\x6da|(?<![\w])orca(?![\w])|codex|coordinator|(?<![-\w])(?:workers?|workstreams?|subagents?)(?![\w'])|dispatch:|\bw-?\d{2}[a-z0-9-]*\b|摸底|任务书|切片|合入|items?\s*(?:[#:_-]\s*)?\d{2,}\b", re.I)
        for path in (ROOT / "datasets/honestenv-sql-vertical/README.md", ROOT / "datasets/honestenv-sql-vertical/build.py", ROOT / "docs/hf-dataset.md"):
            self.assertIsNone(pattern.search(path.read_text()), str(path))
        for text in ("w27", "W-27", "w25-round6", "feat-w25-r5b-v2", "Orca", "切片", "item43", "items 43", "worker", "workers", "\x2fvar\x2ffolders\x2fx", "pytest-of-wang\x63ai2", "unix:///run/user/501/podman/podman.sock", "合入", "subagent", "workstream", "dispatch:abc", "item #43", "item-43", "item_43", "items: 43"):
            self.assertIsNotNone(pattern.search(text), text)
        for text in ("/app", "/tests/test.sh", "/logs/verifier", "workspace", "coworker", "coworkers", "norcal", "owner", "task", "agent", "w3c", "/tmp/build", "PR #57", "test", "solution", "environment", "audit", "train", "eval", "schema", "Docker", "Harbor", "SQL", "fixture", "query", "replay", "dataset", "factory", "pilot", "item 4 of the list", "workers' logs"):
            self.assertIsNone(pattern.search(text), text)

    def test_data_has_no_local_identity(self):
        import re
        pattern = re.compile(rb"\xe5\x90\x88\xe5\x85\xa5|(?<![-\w])(?:workers?|workstreams?|subagents?)(?![\w\x27])|dispatch:|items?\s*(?:[#:_-]\s*)?\d{2,}\b|\x2fUsers\x2f|\x2fhome\x2f[^/\s]+|\x2fprivate\x2f(?:tmp|var)\x2f|\x2fvar\x2ffolders\x2f|wang\x63ai2|unix:///[^\s]*?/(?:docker|podman)\.sock|coli\x6da", re.I)
        for path in (ROOT / "datasets/honestenv-sql-vertical/data").glob("*.jsonl"):
            for line in path.read_text().splitlines():
                row = json.loads(line)
                files = row.pop("files")
                self.assertIsNone(pattern.search(json.dumps(row).encode()), str(path))
                for name, value in files.items():
                    raw = base64.b64decode(value[7:], validate=True) if value.startswith("base64:") else value.encode()
                    self.assertIsNone(pattern.search(name.encode() + b"\n" + raw), f"{path}: {name}")
        for text in (b"/app", b"/tests/test.sh", b"/logs/verifier", b"workspace", b"owner", b"task", b"agent", b"w3c", b"/tmp/build", b"PR #57", b"test", b"solution", b"environment", b"audit", b"train", b"eval", b"schema", b"Docker", b"Harbor", b"SQL", b"fixture", b"query", b"replay", b"dataset", b"factory", b"pilot"):
            self.assertIsNone(pattern.search(text), text)
        for text in (b"\x2fUsers\x2fexample", b"\x2fhome\x2falice", b"\x2fprivate\x2ftmp\x2fsecret", b"\x2fprivate\x2fvar\x2fsecret", b"unix:///run/docker.sock", b"COLI\x4dA", b"\x2fvar\x2ffolders\x2fx", b"pytest-of-wang\x63ai2", b"unix:///run/user/501/podman/podman.sock", "合入".encode(), b"subagent", b"workstream", b"dispatch:abc", b"item #43", b"item-43", b"item_43", b"items: 43"):
            self.assertIsNotNone(pattern.search(text), text)

    def test_replay_socket_normalization(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task"
            (path / "audit").mkdir(parents=True)
            (path / "instruction.md").write_text("instruction")
            (path / "task.toml").write_text("configuration")
            (path / "audit/REPLAY.md").write_text("unix:///home/alice/.docker/run/docker.sock")
            (path / "audit/other.md").write_text("unix:///run/docker.sock")
            files = builder.task_row(path, {"split": "train"}, "pilot")["files"]
            self.assertEqual(files["audit/REPLAY.md"], "<docker-socket>")
            self.assertEqual(files["audit/other.md"], "unix:///run/docker.sock")
