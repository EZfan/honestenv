"""Version and verify the task files in a pack."""
import hashlib
import json
from datetime import date as today
from pathlib import Path

from . import __version__


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def digest_json(value):
    return _hash(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode())


def task_digest(task_dir):
    root = Path(task_dir)
    return {p.relative_to(root).as_posix(): _hash(p.read_bytes()) for p in sorted(root.rglob('*'))
            if p.is_file() and '__pycache__' not in p.relative_to(root).parts
            and p.name != '.DS_Store' and not p.name.endswith('.pyc')}


def pack_digest(pack_dir):
    root = Path(pack_dir)
    return {p.name: digest_json(task_digest(p)) for p in sorted(root.iterdir()) if p.is_dir() and (p / 'task.toml').is_file()}


def _snapshot(root):
    tasks = pack_digest(root)
    files = {f'{name}/{path}': digest for name in tasks for path, digest in task_digest(root / name).items()}
    return tasks, files


def _read(root):
    return json.loads((root / 'FREEZE.json').read_text(encoding='utf-8'))


def _write(root, data):
    (root / 'FREEZE.json').write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def _date(value):
    value = value or today.today().isoformat()
    if today.fromisoformat(value).isoformat() != value:
        raise ValueError('date must be YYYY-MM-DD')
    return value


def freeze(pack_dir, version, date=None, *, revise=None, reason=None):
    from .profile import profile_identity

    root = Path(pack_dir)
    if not version or not version.strip():
        raise ValueError('version must not be empty')
    date = _date(date)
    tasks, files = _snapshot(root)
    path = root / 'FREEZE.json'
    if path.exists():
        data = _read(root)
        changed = sorted(k for k in tasks.keys() | data['tasks'].keys() if tasks.get(k) != data['tasks'].get(k))
        if not changed and files == data['files'] and version == data['version']:
            return 'unchanged'
        if not revise:
            raise ValueError('pack differs from freeze; changed tasks: ' + (', '.join(changed) or '(none; version differs)'))
        if version == data['version'] or not reason or not reason.strip():
            raise ValueError('revision requires a different version and a non-empty reason')
        data['revisions'].append(dict(version=version, previous_version=data['version'], date=date, reason=reason, changed=changed))
        data.update(version=version, frozen_on=date, honestenv_version=__version__, quality_profile=profile_identity(), tasks=tasks, files=files)
        _write(root, data)
        return 'revised'
    lineage = root / 'lineage.json'
    generator = None
    if lineage.exists():
        source = json.loads(lineage.read_text(encoding='utf-8'))
        generator = {k: source.get(k) for k in ('generator', 'generator_version', 'seed', 'count_requested')}
    data = dict(schema=1, pack=root.name, version=version, frozen_on=date, honestenv_version=__version__, quality_profile=profile_identity(), generator=generator, tasks=tasks, files=files, revisions=[], retracted=[])
    _write(root, data)
    return 'frozen'


def verify(pack_dir):
    root = Path(pack_dir)
    if not (root / 'FREEZE.json').exists():
        return False, ['not frozen'], []
    data = _read(root)
    tasks, files = _snapshot(root)
    problems = []
    for name in sorted(tasks.keys() - data['tasks'].keys()):
        problems.append(f'added: {name}')
    for name in sorted(data['tasks'].keys() - tasks.keys()):
        problems.append(f'removed: {name}')
    for name in sorted(tasks.keys() & data['tasks'].keys()):
        paths = sorted(p for p in files.keys() | data['files'].keys() if p.startswith(name + '/') and files.get(p) != data['files'].get(p))
        if tasks[name] != data['tasks'][name] or paths:
            problems.append(f"changed: {name}: {', '.join(paths) or 'task digest'}")
    return not problems, problems, data['retracted']


def retract(pack_dir, task_id, reason, date=None):
    root = Path(pack_dir)
    data = _read(root)
    if task_id not in data['tasks'] or not (root / task_id / 'task.toml').is_file():
        raise ValueError(f'unknown task: {task_id}')
    if any(item['id'] == task_id for item in data['retracted']):
        raise ValueError(f'already retracted: {task_id}')
    if not reason or not reason.strip():
        raise ValueError('reason must not be empty')
    data['retracted'].append(dict(id=task_id, date=_date(date), reason=reason))
    _write(root, data)
