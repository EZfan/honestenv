import hashlib
import json
import os
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import __version__
from .gates.schema import check_schema
from .gates.lint import check_lint
from .gates.baseline import check_baseline
from .package import load, content_hash


def audit(task_dir: Path, state_path: Path, *, tier: str = 'fast', workers: int = 1,
          max_cases: int = 100, timeout_sec: float = 60, resume: bool = False) -> dict:
    if tier not in ('fast', 'full') or workers < 1 or max_cases < 0 or timeout_sec <= 0:
        raise ValueError('invalid audit budget or tier')
    if (task_dir / 'task.toml').is_file():
        task_dirs = [task_dir]
    elif task_dir.is_dir():
        task_dirs = sorted(path for path in task_dir.iterdir() if path.is_dir() and (path / 'task.toml').is_file())
    else:
        task_dirs = []
    if not task_dirs:
        raise ValueError('no task packages found')
    packages = [load(path) for path in task_dirs]
    if any(state_path.resolve().is_relative_to(package.root) for package in packages):
        raise ValueError('output state must be outside audited packages')
    identity = {'tasks': {str(package.root): package.content_hash for package in packages},
                'tier': tier, 'version': __version__, 'plan_version': '2'}
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    state = {'identity': identity, 'cache_key': key, 'results': {}, 'complete': False}
    if resume and state_path.exists():
        state = json.loads(state_path.read_text(encoding='utf-8'))
        if (not isinstance(state, dict) or not isinstance(state.get('results'), dict)
                or any(not isinstance(result, dict) for result in state['results'].values())):
            raise ValueError('invalid resume state')
        if state.get('cache_key') != key or state.get('identity') != identity:
            raise ValueError('resume state does not match task and plan')

    def save():
        state_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(prefix='.audit-', dir=state_path.parent)
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8') as output:
                json.dump(state, output, indent=2)
                output.write('\n')
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, state_path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    checks = {'schema': check_schema, 'lint': check_lint, 'baseline': check_baseline}
    plan = [(f'{package.root.name}:{name}', package, name) for package in packages for name in checks]
    deadline = time.monotonic() + timeout_sec
    state['complete'] = False
    save()
    pending = [(key, package, name) for key, package, name in plan
               if key not in state['results'] or state['results'][key].get('status') in ('error', 'timeout')][:max_cases]
    pool = ThreadPoolExecutor(max_workers=workers)
    futures = {}
    try:
        for case_key, package, name in pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            if name == 'lint':
                futures[pool.submit(lambda package=package: check_lint(package, timeout=max(0.001, deadline - time.monotonic())))] = case_key
            else:
                futures[pool.submit(checks[name], package)] = case_key
        try:
            for future in as_completed(futures, timeout=max(0, deadline - time.monotonic())):
                case_key = futures[future]
                try:
                    result = future.result()
                    state['results'][case_key] = {'status': 'checked', 'passed': result.passed, 'details': result.details}
                except subprocess.TimeoutExpired:
                    state['results'][case_key] = {'status': 'timeout'}
                except Exception as error:
                    state['results'][case_key] = {'status': 'error', 'reason': str(error)}
                save()
        except TimeoutError:
            for future, case_key in futures.items():
                if not future.done():
                    state['results'][case_key] = {'status': 'timeout'}
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        for package in packages:
            if content_hash(package) != package.content_hash:
                state['results'][f'{package.root.name}:integrity'] = {'status': 'error', 'reason': 'task content changed'}
        state['complete'] = all(case_key in state['results'] for case_key, _, _ in plan)
        save()
    return state
