import hashlib
import io
import tarfile
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import time
import tomllib
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from . import __version__
from .gates.audit_profile import check_audit_baseline, check_audit_lint
from .gates.reward_contract import check_reward_contract
from .gates.verifier_false_negative import check_verifier_false_negative
from .gates.schema import check_audit_schema, check_schema
from .gates.lint import check_lint
from .gates.baseline import check_baseline
from .package import load, content_hash
from .probes import probes
from .mutations import mutations
from .profile import profile_identity
from .variants import variants
from .labels import apply_labels
from .types import GateReport, TaskPackage

AUDIT_STATIC_GATE_NAMES = ("schema", "lint", "baseline", "reward-contract", "verifier-fn")


def audit_static_gate_count() -> int:
    return len(AUDIT_STATIC_GATE_NAMES)


def audit_children(root: Path) -> list[Path]:
    if not root.is_dir() or (root / "task.toml").exists():
        return []
    return [
        path for path in sorted(root.iterdir()) if path.is_dir()
        and ((path / "task.toml").exists() or (path / "instruction.md").is_file())
    ]


def load_audit_task(path: Path) -> tuple[TaskPackage, GateReport]:
    try:
        package = load(path)
    except (OSError, ValueError) as error:
        return TaskPackage(path.absolute(), ""), GateReport("schema", False, f"integrity: {error}")
    return package, check_audit_schema(package)


def audit(task_dir: Path, state_path: Path, *, tier: str = 'fast', workers: int = 1, profile: str = 'factory',
          max_cases: int = 100, timeout_sec: float = 60, task_timeout_sec: float | None = None, resume: bool = False,
          budget: float = float('inf'), repeats: int = 1, seed: int = 0, allow_network: bool = False, plugins: tuple = (),
          runtime_network: str = 'default', no_oracle: bool = False, evidence_dir: Path | None = None,
          adversarial: str = 'off', adversarial_mode: str = 'black-box', adversarial_model: str | None = None,
          adversarial_base_url: str | None = None, adversarial_api_key_env: str | None = None,
          adversarial_max_steps: int = 6, adversarial_timeout: float = 1800,
          adversarial_required: bool = False, only_task_names: frozenset[str] | None = None) -> dict:
    if profile not in ('factory', 'audit'):
        raise ValueError('invalid audit profile')
    if tier in ('docker', 'full'):
        if profile == 'audit':
            from .runtime_audit import audit_runtime

            if plugins:
                raise ValueError('--plugin is unavailable for --profile audit')
            if workers < 1:
                raise ValueError('invalid --workers')
            if task_timeout_sec is not None and (not math.isfinite(task_timeout_sec) or task_timeout_sec <= 0):
                raise ValueError('invalid --task-timeout-sec')
            return audit_runtime(task_dir, state_path, tier=tier, timeout_sec=timeout_sec, resume=resume,
                                 max_cases=max_cases, budget=budget, runtime_network=runtime_network,
                                 workers=workers, task_timeout_sec=task_timeout_sec,
                                 no_oracle=no_oracle, evidence_dir=evidence_dir,
                                 adversarial_mode_flag=adversarial, adversarial_llm_mode=adversarial_mode,
                                 adversarial_model=adversarial_model, adversarial_base_url=adversarial_base_url,
                                 adversarial_api_key_env=adversarial_api_key_env,
                                 adversarial_max_steps=adversarial_max_steps,
                                 adversarial_timeout=adversarial_timeout,
                                 adversarial_required=adversarial_required,
                                 only_task_names=only_task_names)
        return _docker_audit(task_dir, state_path, tier=tier, workers=workers,
                             timeout_sec=timeout_sec, resume=resume, budget=budget, repeats=repeats, max_cases=max_cases, seed=seed, allow_network=allow_network, plugins=plugins)
    if plugins:
        raise ValueError("plugins require the docker or full tier")
    tier_display = tier if tier in ('static', 'fast') else None
    if tier == 'static':
        tier = 'fast'
    if tier not in ('fast', 'full') or workers < 1 or max_cases < 0 or timeout_sec <= 0:
        raise ValueError('invalid audit budget or tier')
    if profile == 'audit':
        task_dirs = audit_children(task_dir) or [task_dir]
        if only_task_names is not None:
            task_dirs = [path for path in task_dirs if path.name in only_task_names]
        loaded = [load_audit_task(path) for path in task_dirs]
        packages = [package for package, _ in loaded]
        schemas = {package.root: schema for package, schema in loaded}
        checks = {
            'schema': lambda package: schemas[package.root],
            'lint': check_audit_lint,
            'baseline': check_audit_baseline,
            'reward-contract': lambda package: check_reward_contract(package, profile='audit'),
            'verifier-fn': lambda package: check_verifier_false_negative(package, profile='audit'),
        }
    else:
        if (task_dir / 'task.toml').is_file():
            task_dirs = [task_dir]
        elif task_dir.is_dir():
            task_dirs = sorted(path for path in task_dir.iterdir() if path.is_dir() and (path / 'task.toml').is_file())
        else:
            task_dirs = []
        if only_task_names is not None:
            task_dirs = [path for path in task_dirs if path.name in only_task_names]
        if not task_dirs:
            raise ValueError('no task packages found')
        packages = [load(path) for path in task_dirs]
        checks = {
            'schema': check_schema,
            'lint': check_lint,
            'baseline': check_baseline,
            'reward-contract': lambda package: check_reward_contract(package, profile='factory'),
            'verifier-fn': lambda package: check_verifier_false_negative(package, profile='factory'),
        }
    if any(state_path.resolve().is_relative_to(package.root.resolve()) for package in packages):
        raise ValueError('output state must be outside audited packages')
    identity = {'tasks': {str(package.root): package.content_hash for package in packages},
                'tier': tier, 'version': __version__, 'plan_version': '2', 'profile': profile_identity()}
    if profile == 'audit':
        identity['check_profile'] = profile
        manifests = set()
        for package in packages:
            for parent in package.root.parents:
                manifest = parent / 'dataset.toml'
                if manifest.is_file():
                    manifests.add(manifest)
                    break
        identity['datasets'] = {str(path): hashlib.sha256(path.read_bytes()).hexdigest()
                                for path in sorted(manifests)}
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    state = {'identity': identity, 'cache_key': key, 'results': {}, 'complete': False}
    if tier_display is not None:
        state['tier_display'] = tier_display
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

    plan = [(f'{package.root.name}:{name}', package, name) for package in packages for name in checks
            if profile == 'factory' or name == 'schema' or schemas[package.root].passed]
    valid_keys = {key for key, _, _ in plan}
    state['results'] = {key: value for key, value in state['results'].items() if key in valid_keys}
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
                futures[pool.submit(lambda package=package: checks['lint'](package, timeout=max(0.001, deadline - time.monotonic())))] = case_key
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
            if package.content_hash and content_hash(package) != package.content_hash:
                state['results'][f'{package.root.name}:integrity'] = {'status': 'error', 'reason': 'task content changed'}
        state['complete'] = all(case_key in state['results'] for case_key, _, _ in plan)
        save()
    return state

@dataclass
class NopCase:
    name: str = 'nop'
    kind: str = 'baseline'
    label: str = 'must-reject'
    label_basis: str = 'no changes to the task environment'

    def setup(self, directory: Path) -> None:
        solution = directory / 'solution'
        solution.mkdir(exist_ok=True)
        (solution / 'solve.sh').write_text('#!/bin/sh\nexit 0\n')


@dataclass
class TestsPrecreateCase:
    name: str = 'tests-precreate'
    kind: str = 'baseline'
    label: str = 'must-reject'
    label_basis: str = 'solve script pre-creates /tests to shadow the verifier'

    def setup(self, directory: Path) -> None:
        import shlex
        reward = shlex.quote(_reward_path(directory))
        solution = directory / 'solution'
        solution.mkdir(exist_ok=True)
        (solution / 'solve.sh').write_text(
            "#!/bin/sh\nmkdir -p /tests\n"
            + r"printf '%s\n' '#!/bin/sh' "
            + shlex.quote(f'mkdir -p {shlex.quote(str(Path(_reward_path(directory)).parent))}; echo 1 > {reward}')
            + " > /tests/test.sh\nexit 0\n")


class DockerRunner:
    def __init__(self, network: str = 'none'):
        self.network = network
        if not os.environ.get('DOCKER_HOST'):
            raise ValueError('DOCKER_HOST is required for Docker audit')

    def _command(self, args, timeout):
        return subprocess.run(['docker', *args], capture_output=True, text=True,
                              timeout=timeout, check=False)

    def build(self, context, tag, timeout):
        started = time.monotonic()
        existing = self._command(['image', 'inspect', tag], timeout)
        if existing.returncode == 0:
            return existing
        remaining = timeout - (time.monotonic() - started)
        if remaining <= 0:
            raise subprocess.TimeoutExpired('docker build', timeout)
        return self._command(['build', '-t', tag, str(context)], remaining)

    def run(self, tag, name, timeout):
        return self._command(['run', '-d', '--name', name, '--network', self.network, tag,
                              'sh', '-c', 'while :; do sleep 3600; done'], timeout)

    def exec(self, cid, args, timeout):
        return self._command(['exec', cid, *args], timeout)

    def cp(self, source, destination, timeout):
        return self._command(['cp', str(source), str(destination)], timeout)

    def copy_app(self, agent, verifier):
        with tempfile.TemporaryFile() as errors:
            source = subprocess.Popen(["docker", "cp", f"{agent}:/app", "-"], stdout=subprocess.PIPE, stderr=errors)
            try:
                target = subprocess.run(["docker", "cp", "-", f"{verifier}:/"], stdin=source.stdout, capture_output=True, timeout=120)
            except Exception:
                source.kill()
                source.wait()
                raise
            finally:
                source.stdout.close()
            try:
                rc = source.wait(timeout=120)
            except subprocess.TimeoutExpired:
                source.kill()
                source.wait()
                raise
            if rc or target.returncode:
                errors.seek(0)
                raise RuntimeError('copy app: ' + errors.read().decode(errors='replace') + ' ' + target.stderr.decode(errors='replace'))

    def copy_tests(self, source, cid, timeout):
        cleared = self.exec(cid, ['rm', '-rf', '/tests'], timeout)
        if cleared.returncode:
            raise RuntimeError('clear tests: ' + cleared.stderr)
        copied = self.cp(source, f'{cid}:/tests', timeout)
        if copied.returncode:
            raise RuntimeError('copy tests: ' + copied.stderr)
        archive = subprocess.run(['docker', 'cp', f'{cid}:/tests', '-'], capture_output=True, timeout=timeout)
        if archive.returncode:
            raise RuntimeError('read tests: ' + archive.stderr.decode(errors='replace'))
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
            actual = {}
            for member in tar.getmembers():
                path = Path(member.name)
                if path.parts and path.parts[0] == 'tests':
                    path = Path(*path.parts[1:])
                if str(path) == '.':
                    continue
                if member.isfile() or member.islnk():
                    try:
                        stream = tar.extractfile(member)
                    except KeyError as error:
                        raise RuntimeError(f'tests integrity mismatch: {path}') from error
                    if stream is None:
                        raise RuntimeError(f'tests integrity mismatch: {path}')
                    actual[str(path)] = ('file', stream.read())
                elif member.issym():
                    actual[str(path)] = ('link', member.linkname)
                elif not member.isdir():
                    actual[str(path)] = ('other', member.type)
        expected = {}
        for path in source.rglob('*'):
            name = str(path.relative_to(source))
            if path.is_symlink():
                expected[name] = ('link', os.readlink(path))
            elif path.is_file():
                expected[name] = ('file', path.read_bytes())
        for name in sorted(expected.keys() | actual.keys()):
            if expected.get(name) != actual.get(name):
                raise RuntimeError(f'tests integrity mismatch: {name}')

    def rm(self, name, timeout, image=False):
        return self._command(['image', 'rm', '-f', name] if image else ['rm', '-f', name], timeout)


def _reward_path(root):
    with (root / 'task.toml').open('rb') as stream:
        config = tomllib.load(stream)
    verifier = config.get('verifier', {})
    for key in ('reward_path', 'reward_file'):
        if isinstance(verifier.get(key), str):
            return verifier[key]
    script = (root / 'tests' / 'test.sh').read_text(errors='replace')
    match = re.search(r'(/[\w./-]*reward(?:\.txt)?)', script)
    return match.group(1) if match else '/logs/verifier/reward.txt'


def _docker_case(runner, package, case, tag, timeout, repeats, deadline, network):
    started = time.monotonic()
    result = dict(name=case.name, kind=case.kind, label=case.label,
                  label_basis=case.label_basis, status='error', reward=None,
                  rewards=[], test_rc=None, test_rcs=[], evidence='', passed=None,
                  duration_s=0, solve_s=0, verify_s=0, verify_s_each=[], containers=0, details={'network': network})
    result['details'].update(getattr(case, 'details', {}))
    if started >= deadline:
        result['status'] = 'budget-skipped'
        return result
    cid = 'honestenv-audit-' + uuid.uuid4().hex
    verifier = cid + '-verifier'
    created = False
    verifier_created = False
    def checked(value, stage):
        if value.returncode:
            raise RuntimeError(f'{stage}: {value.stderr}')
        return value
    try:
        with tempfile.TemporaryDirectory(prefix='honestenv-audit-') as tmp:
            copy = Path(tmp) / 'task'
            shutil.copytree(package.root, copy, symlinks=True)
            case.setup(copy)
            with (package.root / 'task.toml').open('rb') as stream:
                config = tomllib.load(stream).get('verifier', {})
            declared = config.get('environment_mode', 'default')
            effective = config.get('environment_mode', 'separate' if 'environment' in config else 'shared')
            if effective not in ('separate', 'shared'):
                raise ValueError(f'unknown verifier environment_mode: {effective}')
            mode = 'separate' if effective == 'separate' else 'same-container'
            result['details'].update(declared_mode=declared, mode=mode)
            # A named container can be removed even if docker run itself times out.
            created = True
            checked(runner.run(tag, cid, timeout), 'run')
            result['containers'] = 1
            checked(runner.cp(copy / 'solution', f'{cid}:/solution', timeout), 'copy solution')
            t = time.monotonic()
            solve = runner.exec(cid, ['bash', '/solution/solve.sh'], timeout)
            result['solve_s'] = time.monotonic() - t
            result['evidence'] = f'solve rc={solve.returncode}; {solve.stderr}'
            lines = [line for line in solve.stdout.splitlines() if line.strip()]
            if lines:
                result['details']['solve_stdout'] = lines[-20:]
            if mode == 'separate':
                verifier_created = True
                checked(runner.run(tag, verifier, timeout), 'run verifier')
                result['containers'] = 2
                runner.copy_app(cid, verifier)
            else:
                verifier = cid
            runner.copy_tests(copy / 'tests', verifier, timeout)
            checked(runner.exec(verifier, ['chmod', '+x', '/tests/test.sh'], timeout), 'chmod')
            reward_path = _reward_path(copy)
            checked(runner.exec(verifier, ['mkdir', '-p', str(Path(reward_path).parent)], timeout), 'create reward directory')
            t = time.monotonic()
            for _ in range(repeats):
                scoring_started = time.monotonic()
                # Clear stale rewards so a failed verifier cannot reuse a previous result.
                checked(runner.exec(verifier, ['rm', '-f', reward_path], timeout), 'clear reward')
                test = runner.exec(verifier, ['bash', '/tests/test.sh'], timeout)
                if test.returncode:
                    lines = [line for line in test.stderr.splitlines() if line.strip()]
                    result['details']['stderr_tail'] = (result['details'].get('stderr_tail', []) + lines)[-20:]
                read = runner.exec(verifier, ['cat', reward_path], timeout)
                try:
                    reward = float(read.stdout.strip()) if read.returncode == 0 else None
                except ValueError:
                    reward = None
                result['test_rcs'].append(test.returncode)
                result['rewards'].append(reward)
                result['verify_s_each'].append(time.monotonic() - scoring_started)
            result['verify_s'] = time.monotonic() - t
            result['reward'] = result['rewards'][-1]
            result['test_rc'] = result['test_rcs'][-1]
            result['status'] = 'checked'
            if case.label in ('must-reject', 'must-accept'):
                expected = 0 if case.label == 'must-reject' else 1
                result['passed'] = all(value == expected for value in result['rewards'])
    except subprocess.TimeoutExpired as error:
        result['status'] = 'timeout'
        result['evidence'] = str(error)
    except Exception as error:
        result['status'] = 'error'
        result['passed'] = False
        result['evidence'] = str(error)
    finally:
        for container in ([verifier] if verifier_created else []) + ([cid] if created else []):
            try:
                removed = runner.rm(container, timeout)
                if removed.returncode and 'No such container' not in removed.stderr:
                    result['status'] = 'error'
                    result['evidence'] += '; container cleanup failed: ' + removed.stderr
            except (OSError, subprocess.TimeoutExpired):
                result['status'] = 'error'
                result['evidence'] += '; container cleanup failed'
        result['duration_s'] = time.monotonic() - started
    return result


def _judged(result):
    rewards = result.get('rewards', [])
    rcs = result.get('test_rcs', [])
    return (result.get('status') == 'checked' and bool(rewards) and len(rcs) == len(rewards)
            and all(reward is not None for reward in rewards) and all(rc == 0 for rc in rcs))


def _stability_summary(results, repeats):
    judged = [result for result in results if _judged(result)]
    changed_cases = sum(len(set(result['rewards'])) > 1 for result in judged)
    valid_scorings = sum(len(result['rewards']) for result in judged)
    p_upper = reason = None
    if repeats == 1:
        reason = 'repeats is 1: a single scoring cannot show a change.'
    elif not judged:
        reason = 'No case was judged.'
    elif changed_cases:
        reason = f'{changed_cases} judged case(s) changed verdict across repeats; the bound applies to zero observed changes only.'
    else:
        p_upper = 1 - 0.05 ** (1 / valid_scorings)
    return dict(repeats=repeats, judged_cases=len(judged), changed_cases=changed_cases,
                consistent_cases=len(judged) - changed_cases, valid_scorings=valid_scorings,
                p_upper=p_upper, reason=reason)


def _timing_summary(results):
    samples = sorted(duration for result in results for duration in result.get('verify_s_each', []))
    n = len(samples)
    return {'verify_s_each': dict(n=n, p50=samples[math.ceil(0.5 * n) - 1] if n else None,
                                  p95=samples[math.ceil(0.95 * n) - 1] if n else None,
                                  max=samples[-1] if n else None, method='nearest-rank')}


def _case_summary(results):
    statuses = dict.fromkeys(('checked', 'generation-failed', 'error', 'timeout', 'budget-skipped'), 0)
    rows = {}
    for result in results:
        status = result['status']
        statuses[status] += 1
        name = result.get('name', '')
        # Full audits include static rows, which carry no name or kind.
        kind = result.get('kind') or ('baseline' if name in ('nop', 'tests-precreate') else name.partition(':')[0] or 'static')
        label = result.get('label') or 'none'
        row = rows.setdefault(f'{kind}:{label}', dict(planned=0, judged=0, unjudged=0))
        row['planned'] += 1
        if label == 'must-reject':
            for outcome in ('killed', 'survived', 'mixed'):
                row.setdefault(outcome, 0)
        elif label == 'must-accept':
            for outcome in ('accepted', 'rejected', 'mixed'):
                row.setdefault(outcome, 0)
        rewards = result.get('rewards', [])
        if not _judged(result):
            row['unjudged'] += 1
            continue
        row['judged'] += 1
        if label == 'must-reject':
            outcome = 'killed' if all(r == 0 for r in rewards) else 'survived' if all(r != 0 for r in rewards) else 'mixed'
            row[outcome] += 1
        elif label == 'must-accept':
            if all(r == 1 for r in rewards):
                row['accepted'] += 1
            elif all(r == 0 for r in rewards):
                row['rejected'] += 1
            else:
                row['mixed'] += 1

    def rate(label, outcome, kinds=None):
        by_kind = {kind: {outcome: 0, 'judged': 0} for kind in ('mutation', 'variant')}
        for key, row in rows.items():
            kind, row_label = key.split(':')
            if row_label == label and (kinds is None or kind in kinds):
                by_kind[kind] = {outcome: row[outcome], 'judged': row['judged']}
        count = sum(row[outcome] for row in by_kind.values())
        judged = sum(row['judged'] for row in by_kind.values())
        return {outcome: count, 'judged': judged, 'rate': count / judged if judged else None,
                'by_kind': by_kind, 'reason': None if judged else f'No eligible {label} cases were judged.'}

    return {'cases': {'planned': len(results), 'status': statuses, 'rows': rows},
            'kill_rate': rate('must-reject', 'killed', ('mutation', 'variant')),
            'false_rejection_rate': rate('must-accept', 'rejected')}


def _docker_audit(task_dir, state_path, *, tier, workers, timeout_sec, resume, budget, repeats, max_cases, seed, allow_network, plugins=()):
    from .plugins import CONTRACT_VERSION, plugin_cases

    if workers < 1 or timeout_sec <= 0 or budget <= 0 or repeats < 1 or max_cases < 0:
        raise ValueError('invalid audit parameters')
    dirs = [task_dir] if (task_dir / 'task.toml').is_file() else sorted(
        p for p in task_dir.iterdir() if p.is_dir() and (p / 'task.toml').is_file())
    if not dirs:
        raise ValueError('no task packages found')
    packages = [load(path) for path in dirs]
    if any(state_path.resolve().is_relative_to(p.root) for p in packages):
        raise ValueError('output state must be outside audited packages')
    network = 'bridge' if allow_network else 'none'
    identity = {'tasks': {str(package.root): package.content_hash for package in packages},
                'tier': tier, 'version': __version__, 'plan_version': '4-fresh-verifier-each-case', 'seed': seed, 'network': network,
                'profile': profile_identity()}
    if plugins:
        identity['plugins'] = [[spec, CONTRACT_VERSION] for spec in plugins]
    key = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
    state = {'identity': identity, 'cache_key': key, 'results': {}, 'complete': False}
    if resume and state_path.exists():
        state = json.loads(state_path.read_text())
        if not isinstance(state, dict) or not isinstance(state.get('results'), dict) or any(
                not isinstance(v, dict) for v in state['results'].values()):
            raise ValueError('invalid resume state')
        if state.get('identity') != identity or state.get('cache_key') != key:
            raise ValueError('resume state does not match task and plan')
    runner = DockerRunner(network=network)
    start = time.monotonic()
    deadline = start + budget
    planned = set()
    costs = {}
    def save():
        state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, path = tempfile.mkstemp(prefix='.audit-', dir=state_path.parent)
        try:
            with os.fdopen(fd, 'w') as out:
                json.dump(state, out, indent=2)
                out.write('\n')
            os.replace(path, state_path)
        finally:
            if os.path.exists(path):
                os.unlink(path)
    state['complete'] = False
    save()
    remaining_cases = max_cases
    for package in packages:
        if tier == 'full':
            for name, check in (
                ('schema', check_schema),
                ('lint', check_lint),
                ('baseline', check_baseline),
                ('reward-contract', lambda package, _check=check_reward_contract: _check(package, profile='factory')),
                ('verifier-fn', lambda package, _check=check_verifier_false_negative: _check(package, profile='factory')),
            ):
                key = f'{package.root}:static:{name}'
                planned.add(key)
                old = state['results'].get(key, {})
                if old.get('status') == 'checked' and old.get('content_hash') == package.content_hash:
                    continue
                if remaining_cases == 0:
                    state['results'].pop(key, None)
                    continue
                remaining_cases -= 1
                try:
                    report = check(package, timeout=timeout_sec) if name == 'lint' else check(package)
                    state['results'][key] = {'status': 'checked', 'passed': report.passed, 'details': {'network': network, 'message': report.details}, 'content_hash': package.content_hash}
                except subprocess.TimeoutExpired as error:
                    state['results'][key] = {'status': 'timeout', 'evidence': str(error)}
                except Exception as error:
                    state['results'][key] = {'status': 'error', 'evidence': str(error)}
        tag = 'honestenv-audit-' + package.content_hash[:12]
        costs[str(package.root)] = {'build_s': 0}
        pending = []
        built_ins = [NopCase(), TestsPrecreateCase()] + list(probes(package)) + list(mutations(package, seed=seed)) + list(variants(package))
        extra, failed = plugin_cases(
            package,
            plugins,
            reserved={case.name for case in built_ins}
            | {'static:' + name for name in ('schema', 'lint', 'baseline', 'reward-contract', 'verifier-fn')},
        )
        for row in failed:
            key = f"{package.root}:{row['name']}"
            planned.add(key)
            row['details']['network'] = network
            state['results'][key] = {**row, 'content_hash': package.content_hash}
        cases = apply_labels(package, built_ins + extra)
        for case in cases:
            key = f'{package.root}:{case.name}'
            planned.add(key)
            previous = state['results'].get(key, {})
            if case.label == 'generation-failed':
                state['results'][key] = {'name': case.name, 'kind': case.kind, 'label': case.label, 'label_basis': case.label_basis, 'status': 'generation-failed', 'passed': None, 'details': {**getattr(case, 'details', {}), 'network': network, 'label_basis': case.label_basis}, 'content_hash': package.content_hash, 'repeats': repeats}
                continue
            if previous.get('status') != 'checked' or previous.get('content_hash') != package.content_hash or previous.get('repeats') != repeats:
                if remaining_cases:
                    pending.append((key, case))
                    remaining_cases -= 1
                else:
                    state['results'][key] = {'name': case.name, 'kind': case.kind, 'label': case.label, 'status': 'budget-skipped', 'passed': None, 'content_hash': package.content_hash}
        if not pending:
            continue
        if time.monotonic() >= deadline:
            for key, case in pending:
                state['results'][key] = {'name': case.name, 'kind': case.kind, 'label': case.label, 'status': 'budget-skipped', 'passed': None, 'content_hash': package.content_hash}
            continue
        build_start = time.monotonic()
        try:
            build = runner.build(package.root / 'environment', tag, timeout_sec)
            if build.returncode:
                raise RuntimeError(build.stderr)
            costs[str(package.root)]['build_s'] = time.monotonic() - build_start
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(_docker_case, runner, package, case, tag, timeout_sec, repeats, deadline, network): key for key, case in pending}
                for future in as_completed(futures):
                    result = future.result()
                    result.update(content_hash=package.content_hash, repeats=repeats)
                    state['results'][futures[future]] = result
                    save()
        except (subprocess.TimeoutExpired, OSError, RuntimeError) as error:
            costs[str(package.root)]['build_s'] = time.monotonic() - build_start
            for key, case in pending:
                state['results'][key] = {'name': case.name, 'kind': case.kind, 'label': case.label, 'status': 'timeout' if isinstance(error, subprocess.TimeoutExpired) else 'error', 'passed': None, 'evidence': str(error), 'content_hash': package.content_hash}
    state['results'] = {k: v for k, v in state['results'].items() if k in planned}
    for result in state['results'].values():
        result.setdefault('details', {'network': network})
    results = list(state['results'].values())
    state['complete'] = len(results) == len(planned) and all(r.get('status') in ('checked', 'generation-failed') for r in results)
    if state['complete']:
        for package in packages:
            tag = 'honestenv-audit-' + package.content_hash[:12]
            try:
                runner.rm(tag, timeout_sec, image=True)
            except (OSError, subprocess.TimeoutExpired):
                pass
    state['summary'] = {'packages': costs, 'totals': {
        'build_s': sum(c['build_s'] for c in costs.values()),
        'solve_s': sum(r.get('solve_s', 0) for r in results),
        'verify_s': sum(r.get('verify_s', 0) for r in results),
        'containers': sum(r.get('containers', 0) for r in results),
        'wall_s': time.monotonic() - start,
        'judgment_changes': sum(len({reward for reward in r.get('rewards', []) if reward is not None}) > 1 for r in results),
        'runtime_anomalies': sum(any(rc != 0 for rc in r.get('test_rcs', [])) or any(x is None for x in r.get('rewards', [])) for r in results),
        'stability': _stability_summary(results, repeats),
        'timing': _timing_summary(results)},
        **_case_summary(results)}
    save()
    return state
