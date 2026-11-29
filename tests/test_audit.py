import json
from pathlib import Path

import pytest

from honestenv.mutations import mutate, replay
from honestenv.probes import make_case, probes
from honestenv.runner import audit
from honestenv.types import GateReport


def test_mutations_replay_and_labels():
    m = mutate('limit = 3', 'off_by_one_boundary', target='3', replacement='4', label='incorrect', label_basis='spec boundary')
    assert m.result == 'limit = 4'
    assert replay(m) == m
    assert mutate('a a', 'omit_requirement', target='a').label == 'generation_failed'
    with pytest.raises(ValueError):
        mutate('3', 'off_by_one_boundary', target='3', replacement='5')


def test_probe_cases_are_unknown_by_default():
    items = probes('OK')
    assert len(items) == 6
    case = make_case(items[0], task_id='t', task_version='1', spec_ref='spec', spec_sha256='abc', artifact_ref='a')
    assert case.expected == 'unknown'
    assert items[0].artifact.endswith('exit 0\n')


def test_audit_budget_resume_and_content_identity(tmp_path, monkeypatch):
    task = tmp_path / 'task'
    task.mkdir()
    (task / 'file').write_text('one')
    import honestenv.runner as runner
    for name in ('check_schema', 'check_lint', 'check_baseline'):
        monkeypatch.setattr(runner, name, lambda package: GateReport('x', True, 'ok'))
    path = tmp_path / 'state.json'
    first = audit(task, path, max_cases=2, workers=2)
    assert not first['complete']
    result = audit(task, path, resume=True)
    assert result['complete']
    assert result['results']['probe:early_exit']['status'] == 'skipped'
    assert json.loads(path.read_text()) == result
    (task / 'file').write_text('two')
    with pytest.raises(ValueError, match='does not match'):
        audit(task, path, resume=True)


def test_cli_audit_incomplete_returns_failure(tmp_path, monkeypatch, capsys):
    import sys
    import honestenv.cli as cli
    monkeypatch.setattr(cli, 'audit', lambda *args, **kwargs: {'complete': False, 'results': {}})
    monkeypatch.setattr(sys, 'argv', ['honestenv', 'audit', str(tmp_path), '--out', str(tmp_path / 'state')])
    assert cli.run() == 1
    assert json.loads(capsys.readouterr().out)['complete'] is False
