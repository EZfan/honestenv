"""Audit plugin contract: an importable module exposes cases(package) -> Iterable[Case].

Setup runs on the host without a timeout; it must be quick and use neither Docker
nor the network. Plugin cases use the same result rows, labels file and summary
as built-ins. Kinds other than mutation and variant do not count in kill_rate.
"""
import importlib
import json

from honestenv.probes import Case
from honestenv.runner import _docker_case as run_case

CONTRACT_VERSION = 1
_RESERVED_PREFIXES = ('probe', 'mutation', 'variant', 'baseline', 'nop', 'tests-precreate')
_LABELS = ('must-reject', 'must-accept', 'unknown', 'generation-failed')


def load_plugin(spec):
    module, separator, attribute = spec.partition(':')
    return getattr(importlib.import_module(module.removesuffix('.py')), attribute if separator else 'cases')


def check_cases(items) -> list[str]:
    problems = []
    names = set()
    for index, case in enumerate(items):
        if not isinstance(case, Case):
            problems.append(f'item {index} is not a Case')
            continue
        name, kind = getattr(case, 'name', None), getattr(case, 'kind', None)
        if not isinstance(name, str) or not name.strip():
            problems.append(f'item {index} needs a non-empty string name')
        else:
            if name.startswith(_RESERVED_PREFIXES):
                problems.append(f'reserved name prefix: {name}')
            if name in names:
                problems.append(f'duplicate name: {name}')
            names.add(name)
        if not isinstance(kind, str) or not kind.strip() or ':' in kind:
            problems.append(f'item {index} needs a non-empty kind without colon')
        elif kind.startswith(_RESERVED_PREFIXES):
            problems.append(f'reserved kind prefix: {kind}')
        if getattr(case, 'label', None) not in _LABELS:
            problems.append(f'item {index} has an invalid label')
        if not isinstance(getattr(case, 'label_basis', None), str):
            problems.append(f'item {index} needs a string label_basis')
        if not callable(getattr(case, 'setup', None)):
            problems.append(f'item {index} needs a callable setup')
        details = getattr(case, 'details', None)
        if not isinstance(details, dict):
            problems.append(f'item {index} needs dict details')
        else:
            try:
                json.dumps(details)
            except (TypeError, ValueError, OverflowError):
                problems.append(f'item {index} needs JSON-serializable details')
    return problems


def plugin_cases(package, specs, reserved=frozenset()):
    cases, errors = [], []
    occupied = set(reserved) | {'plugin:' + spec for spec in specs}
    for spec in specs:
        try:
            items = list(load_plugin(spec)(package))
            collisions = sorted({case.name for case in items if isinstance(case, Case)
                                 and isinstance(getattr(case, 'name', None), str)} & occupied)
            if collisions:
                raise ValueError('name already reserved: ' + ', '.join(collisions))
            problems = check_cases(items)
            if problems:
                raise ValueError('; '.join(problems))
            cases.extend(items)
            occupied.update(case.name for case in items)
        except Exception as exc:
            errors.append(dict(name='plugin:' + spec, kind='plugin', label='unknown',
                               label_basis='plugin: ' + spec, status='error', passed=None,
                               evidence=f'{type(exc).__name__}: {exc}', details={'plugin': spec}))
    return cases, errors
