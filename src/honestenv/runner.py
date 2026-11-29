"""Bounded, resumable audit of static checks and explicitly unexecuted cases."""
import hashlib
import json
import os
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from . import __version__
from .gates.schema import check_schema
from .gates.lint import check_lint
from .gates.baseline import check_baseline
from .package import load, content_hash
from .probes import probes


def audit(task_dir: Path, state_path: Path, *, tier: str = 'fast', workers: int = 1,
          max_cases: int = 100, timeout_sec: float = 60, resume: bool = False) -> dict:
    if tier not in ('fast', 'full') or workers < 1 or max_cases < 0 or timeout_sec <= 0:
        raise ValueError('invalid audit budget or tier')
    package = load(task_dir)
    identity = {'task_sha256': package.content_hash, 'tier': tier, 'version': __version__, 'plan_version': '1'}
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    state = {'identity': identity, 'cache_key': key, 'results': {}, 'complete': False}
    if resume and state_path.exists():
        state = json.loads(state_path.read_text(encoding='utf-8'))
        if state.get('cache_key') != key or state.get('identity') != identity or not isinstance(state.get('results'), dict):
            raise ValueError('resume state does not match task and plan')
    def save():
        state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp = tempfile.mkstemp(prefix='.audit-', dir=state_path.parent)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(state, f, indent=2)
                f.write('\n')
            os.replace(temp, state_path)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    checks = {'schema': check_schema, 'lint': check_lint, 'baseline': check_baseline}
    plan = list(checks) + ['probe:' + p.name for p in probes('EXPECTED')]
    if tier == 'full':
        plan += ['mutation:' + n for n in ('omit_requirement', 'off_by_one_boundary', 'partial_regression', 'noop_stub')]
    deadline = time.monotonic() + timeout_sec
    state['complete'] = False
    save()
    pending = [name for name in plan if name not in state['results']][:max_cases]
    # Checks are launched only while budget remains. Running checks cannot be
    # forcibly stopped by a Python thread; incomplete work is never recorded as passing.
    pool = ThreadPoolExecutor(max_workers=workers)
    futures = {}
    try:
        for name in pending:
            if time.monotonic() >= deadline:
                break
            if name in checks:
                futures[pool.submit(checks[name], package)] = name
            else:
                state['results'][name] = {'status': 'skipped', 'reason': 'requires task-specific artifact and independent label'}
                save()
        try:
            for future in as_completed(futures, timeout=max(0, deadline - time.monotonic())):
                name = futures[future]
                try:
                    result = future.result()
                    state['results'][name] = {'status': 'checked', 'passed': result.passed, 'details': result.details}
                except Exception as error:
                    state['results'][name] = {'status': 'error', 'reason': str(error)}
                save()
        except TimeoutError:
            pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        if content_hash(package) != package.content_hash:
            state['results']['integrity'] = {'status': 'error', 'reason': 'task content changed'}
        state['complete'] = all(name in state['results'] for name in plan)
        save()
    return state
