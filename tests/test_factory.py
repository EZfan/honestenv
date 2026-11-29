import json
from pathlib import Path

import pytest
from honestenv.factory import generate, run


def test_factory_reproducible_resume_and_splits(tmp_path):
    assert list(generate(42, 100)) == list(generate(42, 100))
    path = tmp_path / 'checkpoint.json'
    result = run(42, 100, path)
    assert result == run(42, 100, path)
    assert result['counts']['generated'] == 100
    assert result['counts']['accepted'] + result['counts']['excluded'] == 100
    assert len({x['structure'] for x in result['accepted']}) == len(result['accepted'])
    assert all(x['quality'] == 'pending_manual_review' for x in result['accepted'])
    groups = {}
    for item in result['accepted']:
        groups.setdefault(item['family_id'], set()).add(item['split'])
    assert all(len(splits) == 1 for splits in groups.values())
    with pytest.raises(ValueError, match='configuration'):
        run(43, 100, path)
    assert json.loads(path.read_text()) == result


def test_factory_empty(tmp_path):
    assert run(1, 0, tmp_path / 'empty.json')['counts']['generated'] == 0


def test_interrupted_checkpoint_resumes(tmp_path, monkeypatch):
    import honestenv.factory as factory

    baseline = run(7, 30, tmp_path / 'baseline.json')
    real_replace = factory.os.replace
    writes = 0

    def interrupted(source, destination):
        nonlocal writes
        writes += 1
        if writes == 8:
            raise OSError('simulated interruption')
        real_replace(source, destination)

    monkeypatch.setattr(factory.os, 'replace', interrupted)
    checkpoint = tmp_path / 'resume.json'
    with pytest.raises(OSError, match='interruption'):
        run(7, 30, checkpoint)
    monkeypatch.setattr(factory.os, 'replace', real_replace)
    assert run(7, 30, checkpoint) == baseline
