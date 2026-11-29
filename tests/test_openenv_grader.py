import sys
import types
from pathlib import Path

from honestenv.plugins.openenv_grader import HonestEnvGrader


class Result:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


def test_duck_contract_and_fail_closed(tmp_path, monkeypatch):
    for name in ('openenv', 'openenv.validation', 'openenv.validation.report'):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    sys.modules['openenv.validation.report'].CheckResult = Result
    root = tmp_path
    (root / 'tests').mkdir()
    (root / 'task.toml').write_text('artifacts = ["/app/out"]\n')
    (root / 'tests/test.sh').write_text('grep hello /app/out\n')
    grader = HonestEnvGrader()
    assert grader.applies_to(object())
    assert grader.check_id == 'static.honestenv_incremental'
    result = grader.run(types.SimpleNamespace(root=root))
    assert result.status == 'fail'
    assert any('HE-004' in s for s in result.evidence)
    (root / 'tests/test.sh').unlink()
    assert grader.run(types.SimpleNamespace(root=root)).status == 'error'


def test_behavior_probes_do_not_silently_pass_or_swallow_errors(monkeypatch):
    from honestenv.plugins.openenv_grader import BehaviorProbeGrader
    for name in ('openenv', 'openenv.validation', 'openenv.validation.report'):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    sys.modules['openenv.validation.report'].CheckResult = Result
    subject = object()
    assert BehaviorProbeGrader().run(subject).status == 'skip'
    assert BehaviorProbeGrader([lambda _: (False, 'found')]).run(subject).status == 'fail'
    assert BehaviorProbeGrader([lambda _: (True, 'clean')]).run(subject).status == 'pass'
    def broken(_):
        raise RuntimeError('probe failed')
    assert BehaviorProbeGrader([broken]).run(subject).status == 'error'
