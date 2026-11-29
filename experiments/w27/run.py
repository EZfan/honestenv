"""Build, load and statically check reconstructed dataset rows."""
import base64
import importlib.metadata
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from datasets import load_dataset

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
from honestenv.cli import check_task

subprocess.run([sys.executable, str(ROOT / 'datasets/honestenv-sql-vertical/build.py')], check=True)
dataset = load_dataset(str(ROOT / 'datasets/honestenv-sql-vertical'), download_mode='force_redownload')
print('datasets version:', importlib.metadata.version('datasets'))
expected_fields = {'id', 'source', 'split', 'family_id', 'template', 'parameters_sha256', 'instruction', 'task_toml', 'files'}
for split in ('train', 'eval'):
    assert set(dataset[split][0]) == expected_fields
    print(f'{split}: rows={len(dataset[split])} columns={dataset[split].column_names} first_id={dataset[split][0]["id"]}')
rows = [dataset[split][i] for split in ('train', 'eval') for i in range(len(dataset[split]))]
with tempfile.TemporaryDirectory() as tmp:
    for index, row in enumerate(random.Random(17).sample(rows, 5)):
        path = Path(tmp) / str(index)
        path.mkdir()
        (path / 'instruction.md').write_text(row['instruction'], encoding='utf-8')
        (path / 'task.toml').write_text(row['task_toml'], encoding='utf-8')
        for name, value in row['files'].items():
            if value is None:
                continue
            target = path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(base64.b64decode(value[7:]) if value.startswith('base64:') else value.encode('utf-8'))
        assert check_task(path, static_only=True).passed, row['id']
        print('roundtrip:', row['id'], 'PASS')
with tempfile.TemporaryDirectory() as tmp:
    for index, row in enumerate(rows):
        path = Path(tmp) / str(index)
        path.mkdir()
        (path / 'instruction.md').write_text(row['instruction'], encoding='utf-8')
        (path / 'task.toml').write_text(row['task_toml'], encoding='utf-8')
        for name, value in row['files'].items():
            if value is not None:
                target = path / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(base64.b64decode(value[7:]) if value.startswith('base64:') else value.encode('utf-8'))
        source = ROOT / 'packs' / row['source'] / row['id']
        expected = {p.relative_to(source): p.read_bytes() for p in source.rglob('*') if p.is_file()}
        actual = {p.relative_to(path): p.read_bytes() for p in path.rglob('*') if p.is_file()}
        assert actual == expected, row['id']
    print(f'byte-identical roundtrip: {len(rows)}/{len(rows)} PASS')
try:
    print('trl version:', importlib.metadata.version('trl'))
    from trl.experimental.harbor import HarborSpec
    import inspect
    print('HarborSpec signature:', inspect.signature(HarborSpec))
    with tempfile.TemporaryDirectory() as tmp:
        # Reconstruct a row as a Harbor task subtree before constructing the spec.
        row = rows[0]
        path = Path(tmp) / 'tasks' / row['id']
        path.mkdir(parents=True)
        (path / 'instruction.md').write_text(row['instruction'])
        (path / 'task.toml').write_text(row['task_toml'])
        for name, value in row['files'].items():
            if value is not None:
                target = path / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(base64.b64decode(value[7:]) if value.startswith('base64:') else value.encode())
        harbor_spec = HarborSpec(tmp, agent='bash', num_tasks=1)
        print("HarborSpec: importable; constructor accepts (path, agent='bash', num_tasks=1); it does not validate the task directory at construction; no environment or training executed")
except Exception as exc:
    print('HarborSpec: 未验证:', type(exc).__name__, str(exc))
