"""GitHub Actions workflow commands for honestenv findings."""

from __future__ import annotations

import sys
from pathlib import Path

from ..types import CheckReport
from .sarif import (
    audit_state_findings,
    check_report_findings,
    format_annotation_message,
    location_uri,
    trace_audit_findings,
)

ESCAPE = str.maketrans({"%": "%25", "\r": "%0D", "\n": "%0A", ":": "%3A", ",": "%2C"})


def escape_workflow_value(value: str) -> str:
    return value.translate(ESCAPE)


def _emit(level: str, *, file: str, line: int | None, title: str, message: str) -> None:
    parts = [f"file={escape_workflow_value(file)}"]
    if line is not None and line > 0:
        parts.append(f"line={line}")
    if title:
        parts.append(f"title={escape_workflow_value(title)}")
    body = escape_workflow_value(message)
    print(f"::{level} {','.join(parts)}::{body}", file=sys.stdout)


def emit_state_annotations(state: dict) -> None:
    for finding in audit_state_findings(state):
        level = "error" if finding["level"] == "error" else "warning"
        uri, start_line = location_uri(finding)
        file_path = uri.removeprefix("file://") if uri.startswith("file://") else uri
        message = format_annotation_message(finding)
        _emit(level, file=file_path, line=start_line, title=finding["rule_id"], message=message)


def emit_trace_annotations(report: dict) -> None:
    for finding in trace_audit_findings(report):
        level = "error" if finding["level"] == "error" else "warning"
        uri, start_line = location_uri(finding)
        file_path = uri.removeprefix("file://") if uri.startswith("file://") else uri
        message = format_annotation_message(finding)
        _emit(level, file=file_path, line=start_line, title=finding["rule_id"], message=message)


def emit_rl_gate_annotations(report: dict) -> None:
    findings = report.get("findings")
    if not isinstance(findings, list):
        return
    base_path = str(report.get("path") or "rl-gate")
    for item in findings:
        if not isinstance(item, dict):
            continue
        severity = str(item.get("severity") or "").upper()
        level = "error" if severity == "ERROR" else "warning"
        rule_id = str(item.get("rule_id") or "RL")
        source = str(item.get("source") or base_path)
        message = format_annotation_message(
            {
                "rule_id": rule_id,
                "message": item.get("message"),
                "details": item.get("evidence"),
                "evidence": item.get("evidence"),
            }
        )
        file_path = source if "/" in source or source.endswith((".jsonl", ".eval", ".json")) else base_path
        _emit(level, file=file_path, line=1, title=rule_id, message=message)


def emit_check_annotations(reports: list[CheckReport]) -> None:
    for finding in check_report_findings(reports):
        level = "error" if finding["level"] == "error" else "warning"
        uri, start_line = location_uri(finding)
        file_path = uri.removeprefix("file://") if uri.startswith("file://") else uri
        message = format_annotation_message(finding)
        _emit(level, file=file_path, line=start_line, title=finding["rule_id"], message=message)