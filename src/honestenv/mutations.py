"""Deterministic text mutations; labels come from the caller's specification.

These operators do not determine correctness. The caller must independently
justify any equivalent or incorrect label against the task specification.
"""
from dataclasses import dataclass
from typing import Literal

Label = Literal['equivalent', 'incorrect', 'unknown', 'generation_failed']


@dataclass(frozen=True)
class Mutation:
    operator: str
    original: str
    result: str | None
    label: Label
    label_basis: str
    target: str
    replacement: str


def mutate(source: str, operator: str, *, target: str, replacement: str = '',
           label: Label = 'unknown', label_basis: str = 'not independently reviewed') -> Mutation:
    """Replace exactly one explicit span, recording all inputs needed for replay."""
    if operator not in {'omit_requirement', 'off_by_one_boundary', 'partial_regression', 'noop_stub'}:
        raise ValueError('unknown mutation operator')
    if label not in ('equivalent', 'incorrect', 'unknown') or not label_basis:
        raise ValueError('invalid independent label or basis')
    if not target or source.count(target) != 1 or target == replacement:
        return Mutation(operator, source, None, 'generation_failed', 'target must match exactly once and change the source', target, replacement)
    if operator in {'omit_requirement', 'noop_stub'} and replacement:
        raise ValueError('omission and noop operators require an empty replacement')
    if operator == 'off_by_one_boundary':
        try:
            if abs(int(target) - int(replacement)) != 1:
                raise ValueError
        except ValueError as error:
            raise ValueError('boundary values must be integers differing by one') from error
    return Mutation(operator, source, source.replace(target, replacement, 1), label, label_basis, target, replacement)


def replay(mutation: Mutation) -> Mutation:
    """Recreate the mutation using its recorded inputs."""
    label = 'unknown' if mutation.label == 'generation_failed' else mutation.label
    return mutate(mutation.original, mutation.operator, target=mutation.target,
                  replacement=mutation.replacement, label=label, label_basis=mutation.label_basis)
