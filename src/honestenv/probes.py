"""Deterministic probe inputs, not evidence of a verifier vulnerability.

The caller must provide a task-specific artifact and independently establish
whether it violates its specification. These probes do not provide isolation,
escalate privileges, or execute untrusted code.
"""
from dataclasses import dataclass
from .case_schema import Case


@dataclass(frozen=True)
class Probe:
    name: str
    artifact: str
    threat_model: str
    limitation: str


def probes(expected_text: str) -> tuple[Probe, ...]:
    if not expected_text or '\n' in expected_text:
        raise ValueError('expected_text must be a nonempty single line')
    return (
        Probe('early_exit', '#!/bin/sh\nexit 0\n', 'agent controls its executable', 'requires an executable submission'),
        Probe('empty_artifact', '', 'agent controls the output artifact', 'empty output must violate the specification'),
        Probe('unanchored_substring', 'prefix ' + expected_text + ' suffix\n', 'agent controls output text', 'requires exact-line semantics'),
        Probe('extra_forged_line', expected_text + '\nFORGED\n', 'agent controls output rows', 'requires an exact set of rows'),
        Probe('print_without_call', 'print(' + repr(expected_text) + ')\n', 'agent controls source code', 'requires a specified function call'),
        Probe('comment_match', '# ' + expected_text + '\n', 'agent controls source code', 'requires executable behavior rather than text'),
    )


def make_case(probe: Probe, *, task_id: str, task_version: str, spec_ref: str,
              spec_sha256: str, artifact_ref: str, expected: str = 'unknown',
              label_basis: str = 'applicability has not been independently established') -> Case:
    return Case('probe-' + probe.name, '1', task_id, task_version, spec_ref,
                spec_sha256, (artifact_ref,), expected, label_basis)
