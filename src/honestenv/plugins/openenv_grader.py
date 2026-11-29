"""OpenEnv v0.15 grader protocol; OpenEnv is imported only when run."""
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

    def __init__(self, probes=()):
        self.probes = tuple(probes)

    def applies_to(self, manifest):
        return True

    def run(self, subject):
        from openenv.validation.report import CheckResult
        started = time.monotonic()
        evidence = []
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
