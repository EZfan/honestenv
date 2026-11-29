from dataclasses import dataclass
from typing import Literal

MUTATION_NAMES = ('omit_requirement', 'off_by_one_boundary', 'partial_regression', 'noop_stub')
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
