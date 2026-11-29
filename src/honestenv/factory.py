"""A deterministic, resumable single-domain SQL candidate funnel.

Candidates are specifications, not released benchmark tasks. Quality review is
explicitly pending and must happen before distribution.
"""
import hashlib
import json
import os
import random
from pathlib import Path


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def generate(seed, count):
    if count < 0:
        raise ValueError('count must be nonnegative')
    rng = random.Random(seed)
    for i in range(count):
        family = rng.randrange(max(2, count // 3))
        yield {'id': f'{seed}-{i}', 'source': 'parameterized-sql-v1',
               'family_id': f'window-{family}', 'structure': _hash(['window-template', i % 50]),
               'parameters': {'window': rng.randrange(1, 366), 'threshold': rng.randrange(1, 10001)}}


def run(seed, count, checkpoint, *, eval_fraction=0.2):
    """Persist an atomic checkpoint per candidate; reject incompatible resumes."""
    if not 0 <= eval_fraction <= 1:
        raise ValueError('eval_fraction must be between zero and one')
    path = Path(checkpoint)
    tmp = path.with_name(path.name + '.tmp')
    tmp.unlink(missing_ok=True)
    config = {'seed': seed, 'count': count, 'eval_fraction': eval_fraction, 'version': 1}
    if path.exists():
        try:
            state = json.loads(path.read_text())
        except json.JSONDecodeError as exc:
            raise ValueError('checkpoint is corrupted') from exc
        if state['config'] != config:
            raise ValueError('checkpoint configuration mismatch')
    else:
        state = {'config': config, 'cursor': 0, 'accepted': [], 'excluded': []}
    candidates = list(generate(seed, count))
    seen_content = {_hash(x['parameters']) for x in state['accepted']}
    seen_structures = {x['structure'] for x in state['accepted']}
    for candidate in candidates[state['cursor']:]:
        content = _hash(candidate['parameters'])
        if content in seen_content:
            state['excluded'].append({'id': candidate['id'], 'reason': 'duplicate_content'})
        elif candidate['structure'] in seen_structures:
            state['excluded'].append({'id': candidate['id'], 'reason': 'duplicate_structure'})
        else:
            seen_content.add(content)
            seen_structures.add(candidate['structure'])
            value = int(_hash([seed, candidate['family_id']])[:16], 16) / 2**64
            candidate['split'] = 'eval' if value < eval_fraction else 'train'
            candidate['quality'] = 'pending_manual_review'
            state['accepted'].append(candidate)
        state['cursor'] += 1
        state['counts'] = {'generated': state['cursor'], 'accepted': len(state['accepted']), 'excluded': len(state['excluded'])}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(state, sort_keys=True, indent=2) + '\n')
        os.replace(tmp, path)
    if not path.exists():
        state['counts'] = {'generated': 0, 'accepted': 0, 'excluded': 0}
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(state, sort_keys=True, indent=2) + '\n')
        os.replace(tmp, path)
    return state
