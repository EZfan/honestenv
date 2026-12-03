"""OpenEnv v0.15 grader protocol; OpenEnv is imported only when run."""
import subprocess
import time
import tomllib
from pathlib import Path

from honestenv.gates.baseline import grep_warnings
from honestenv.gates.python_verifier import python_verifier_warnings


class HonestEnvGrader:
    check_id = 'static.honestenv_incremental'
    level = 1  # Level.STATIC is an IntEnum
    requires_capabilities = frozenset()
    requires_provider = frozenset()
    depends_on = ()

    def applies_to(self, manifest):
        return True

    def run(self, subject):
        from openenv.validation.report import CheckResult
        started = time.monotonic()
        try:
            root = Path(subject.root)
            config = tomllib.loads((root / 'task.toml').read_text())
            script = (root / 'tests/test.sh').read_text()
            findings = grep_warnings(script, config.get('artifacts', [])) + python_verifier_warnings(root)
            status = 'fail' if findings else 'pass'
        except (OSError, ValueError, TypeError) as exc:
            findings, status = [f'{type(exc).__name__}: {exc}'], 'error'
        return CheckResult(check_id=self.check_id, status=status, evidence=findings,
                           measured={'finding_count': len(findings)}, duration_s=time.monotonic() - started)


class BehaviorProbeGrader:
    """Run explicitly supplied behavioral probes; absence is a skip, never a pass.

    Probe callables receive the OpenEnv subject and return (passed, evidence).
    Callers own isolation and must only supply probes safe for their provider.
    """
    check_id = 'semantic.honestenv_probes'
    level = 3
    requires_capabilities = frozenset()
    requires_provider = frozenset()
    depends_on = ()

    def __init__(self, probes=None):
        self.probes = None if probes is None else tuple(probes)

    def applies_to(self, manifest):
        return True

    def run(self, subject):
        from openenv.validation.report import CheckResult
        started = time.monotonic()
        evidence = []
        if self.probes is None:
            return self._run_default(subject, CheckResult, started)
        status = 'skip' if not self.probes else 'pass'
        try:
            for probe in self.probes:
                passed, message = probe(subject)
                if type(passed) is not bool or not isinstance(message, str):
                    raise ValueError('probe must return (bool, str)')
                evidence.append(message)
                if not passed:
                    status = 'fail'
        except Exception as exc:
            status = 'error'
            evidence.append(f'{type(exc).__name__}: {exc}')
        if not self.probes:
            evidence.append('No behavioral probes supplied')
        return CheckResult(check_id=self.check_id, status=status, evidence=evidence,
                           measured={'probe_count': len(self.probes)}, duration_s=time.monotonic() - started)

    def _run_default(self, subject, result_type, started):
        from honestenv.package import load
        from honestenv.probes import probes
        from honestenv.runner import DockerRunner
        from honestenv.plugins import run_case
        runner = None
        tag = None
        evidence = []
        status = 'skip'
        selected = []
        try:
            package = load(Path(subject.root))
            selected = [case for case in probes(package) if case.name in
                        ('probe:early-exit', 'probe:empty-artifact')]
            if len(selected) != 2:
                raise RuntimeError('required behavioral probes unavailable')
            runner = DockerRunner()
            tag = 'honestenv-openenv-' + package.content_hash[:12]
            built = runner.build(package.root / 'environment', tag, 120)
            if built.returncode:
                raise RuntimeError('Docker build failed: ' + built.stderr)
            status = 'pass'
            for case in selected:
                result = run_case(runner=runner, package=package, case=case, tag=tag, timeout=120,
                                  repeats=1, deadline=time.monotonic() + 300, network='none')
                evidence.append(f"{case.label}: {case.name}: {result['status']} reward={result['reward']} {result['evidence']}")
                if result['status'] != 'checked':
                    status = 'skip'
                elif case.label == 'must-reject' and result['reward'] != 0 and status != 'skip':
                    status = 'fail'
        except subprocess.TimeoutExpired as exc:
            status = 'error'
            evidence.append(f'{type(exc).__name__}: {exc}')
        except (OSError, ValueError, RuntimeError) as exc:
            status = 'skip'
            evidence.append(f'Docker/probe unavailable: {type(exc).__name__}: {exc}')
        except Exception as exc:
            status = 'error'
            evidence.append(f'{type(exc).__name__}: {exc}')
        finally:
            if runner is not None and tag is not None:
                try:
                    removed = runner.rm(tag, 120, image=True)
                    if removed.returncode:
                        if status != 'error':
                            status = 'skip'
                        evidence.append('Docker image cleanup failed: ' + removed.stderr)
                except Exception as exc:
                    if status != 'error':
                        status = 'skip'
                    evidence.append(f'Docker image cleanup failed: {exc}')
        return result_type(check_id=self.check_id, status=status, evidence=evidence,
                           measured={'probe_count': len(selected)}, duration_s=time.monotonic() - started)
