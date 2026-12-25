"""SARIF 2.1.0 serialization for honestenv audit and check results."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .. import __version__
from ..types import CheckReport

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
_LINE_PATTERNS = (
    re.compile(r"(?m)^(?P<file>[^:]+):(?P<line>\d+)(?::\d+)?:\s"),
    re.compile(r"(?m)line (?P<line>\d+)\b", re.IGNORECASE),
    re.compile(r"(?m):(?P<line>\d+):\d+"),
)

_FINDING_LEVELS = {
    "confirmed_vuln": "error",
    "oracle_fails": "error",
    "partial_reward_review": "warning",
    "failed": "error",
    "env_broken": "warning",
    "build_failed": "warning",
    "image_unavailable": "warning",
    "unsupported": "warning",
    "timeout": "warning",
}

_RUNTIME_REPORT_CLASSIFICATIONS = frozenset({
    "confirmed_vuln",
    "oracle_fails",
    "partial_reward_review",
    "env_broken",
    "build_failed",
    "image_unavailable",
    "unsupported",
    "timeout",
    "failed",
})


def _coerce_text(value: Any, *, fallback: str = "") -> str:
    if value is None:
        return fallback
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    return str(value)


def _parse_line(details: Any) -> int | None:
    text = _coerce_text(details, fallback="")
    if not text:
        return None
    for pattern in _LINE_PATTERNS:
        match = pattern.search(text)
        if match:
            return int(match.group("line"))
    return None


def _runtime_level(classification: str, scope: str | None) -> str:
    if classification == "confirmed_vuln":
        return "warning" if scope == "harness" else "error"
    return _FINDING_LEVELS.get(classification, "warning")


def _static_rule_id(gate: str) -> str:
    return f"honestenv/static/{gate}"


def _runtime_rule_id(classification: str) -> str:
    return f"honestenv/runtime/{classification}"


def _finding_sort_key(finding: dict[str, Any]) -> tuple:
    uri, line = location_uri(finding)
    return (
        uri,
        line or 0,
        finding.get("rule_id") or "",
        _coerce_text(finding.get("message")),
        finding.get("task") or "",
        finding.get("case") or "",
    )


def location_uri(finding: dict[str, Any]) -> tuple[str, int | None]:
    file_path = finding.get("file")
    if file_path:
        path = Path(str(file_path))
        uri = path.as_uri() if path.is_absolute() else f"file://{path.as_posix()}"
        return uri, finding.get("line")
    task = finding.get("task")
    if task:
        uri = f"file://{Path(str(task)).as_posix()}/task.toml"
        return uri, 1
    return "file:///task.toml", 1


def _runtime_message(row: dict[str, Any], classification: str, case: str) -> str:
    segments = [classification]
    if case:
        segments.append(case)
    details = _coerce_text(row.get("details"), fallback="")
    if details:
        segments.append(details)
    reason = _coerce_text(row.get("reason"), fallback="")
    if reason:
        segments.append(reason)
    exception_info = row.get("exception_info")
    if exception_info:
        segments.append(_coerce_text(exception_info))
    replay = row.get("replay")
    if isinstance(replay, dict):
        replay_status = replay.get("status")
        if replay_status:
            segments.append(f"replay={replay_status}")
    evidence_error = row.get("evidence_error")
    if evidence_error:
        segments.append(_coerce_text(evidence_error))
    return " — ".join(segments)


def format_annotation_message(finding: dict[str, Any]) -> str:
    parts = [
        _coerce_text(
            finding.get("message"),
            fallback=finding.get("rule_id") or "honestenv finding",
        )
    ]
    scope = finding.get("finding_scope")
    if scope:
        parts.append(f"scope={scope}")
    if finding.get("case"):
        parts.append(f"case={finding['case']}")
    reward = finding.get("reward")
    if reward is not None:
        parts.append(f"reward={reward}")
    evidence = finding.get("evidence_dir")
    if evidence:
        parts.append(f"evidence={evidence}")
    return " | ".join(parts)


def _row_finding(
    *,
    task: str,
    case: str,
    rule_id: str,
    level: str,
    message: str,
    classification: str | None = None,
    finding_scope: str | None = None,
    reward: float | None = None,
    evidence_dir: str | None = None,
    file: str | None = None,
    line: int | None = None,
    details: str | None = None,
) -> dict[str, Any]:
    confirmed = classification == "confirmed_vuln"
    probe_id = case if case.startswith(("probe:", "adversarial:")) else None
    return {
        "rule_id": rule_id,
        "level": level,
        "message": _coerce_text(message, fallback=rule_id),
        "task": task,
        "case": case or None,
        "classification": classification,
        "finding_scope": finding_scope,
        "reward": reward,
        "confirmed_vuln": confirmed,
        "probe_id": probe_id,
        "evidence_dir": evidence_dir,
        "file": file,
        "line": line,
        "details": details,
    }


def _task_path_for_key(task_paths: dict, task_name: str) -> str:
    for path in task_paths:
        if Path(path).name == task_name:
            return path
    return task_name


def _runtime_row_is_finding(row: dict[str, Any], classification: str | None) -> bool:
    if not classification or classification in ("clean", "passed"):
        return False
    if row.get("passed") is True:
        return False
    if classification in _RUNTIME_REPORT_CLASSIFICATIONS:
        return True
    return row.get("passed") is False


def audit_state_findings(state: dict | None) -> list[dict[str, Any]]:
    if not isinstance(state, dict):
        return []
    results = state.get("results")
    if not isinstance(results, dict):
        return []
    findings: list[dict[str, Any]] = []
    identity = state.get("identity") if isinstance(state.get("identity"), dict) else {}
    task_paths = identity.get("tasks") if isinstance(identity.get("tasks"), dict) else {}

    for key in sorted(results):
        row = results[key]
        if not isinstance(row, dict):
            continue
        task, _, case = key.partition(":")
        task_path = _task_path_for_key(task_paths, task)
        classification = row.get("classification")
        scope = row.get("finding_scope")
        reward = row.get("reward")
        if reward is None and isinstance(row.get("rewards"), list) and row["rewards"]:
            reward = row["rewards"][-1]
        raw_details = row.get("details") if row.get("details") is not None else row.get("reason")
        details_text = _coerce_text(raw_details, fallback="")
        passed = row.get("passed")

        if classification:
            if not _runtime_row_is_finding(row, classification):
                continue
            level = _runtime_level(classification, scope)
            message = _runtime_message(row, classification, case or key)
            findings.append(_row_finding(
                task=task_path,
                case=case or key,
                rule_id=_runtime_rule_id(classification),
                level=level,
                message=message,
                classification=classification,
                finding_scope=scope,
                reward=float(reward) if reward is not None else None,
                evidence_dir=_coerce_text(row.get("evidence_dir"), fallback="") or None,
                line=_parse_line(raw_details),
                details=details_text or None,
            ))
            continue

        if row.get("status") == "checked" and passed is False:
            gate = case or "check"
            findings.append(_row_finding(
                task=task_path,
                case=gate,
                rule_id=_static_rule_id(gate),
                level="error",
                message=details_text or f"{gate} failed",
                file=str(Path(task_path) / "task.toml"),
                line=_parse_line(raw_details) or 1,
                details=details_text or None,
            ))
        elif row.get("status") in ("error", "timeout"):
            gate = case or "check"
            findings.append(_row_finding(
                task=task_path,
                case=gate,
                rule_id=_static_rule_id(gate),
                level="error",
                message=details_text or _coerce_text(row.get("status"), fallback="error"),
                file=str(Path(task_path) / "task.toml"),
                line=1,
                details=details_text or None,
            ))

    findings.sort(key=_finding_sort_key)
    return findings


def trace_audit_findings(report: dict | None) -> list[dict[str, Any]]:
    if not isinstance(report, dict):
        return []
    findings: list[dict[str, Any]] = []
    raw = report.get("findings")
    if not isinstance(raw, list):
        return []
    base_path = str(report.get("path") or "")
    for item in raw:
        if not isinstance(item, dict):
            continue
        rule_id = item.get("rule_id")
        level = item.get("level")
        message = item.get("message")
        if not isinstance(rule_id, str) or not isinstance(level, str):
            continue
        file_path = item.get("file")
        if not file_path and base_path:
            file_path = f"{base_path.rstrip('/')}/trial.log"
        findings.append(_row_finding(
            task=item.get("task") or base_path or "trace",
            case=item.get("trial"),
            rule_id=rule_id,
            level=level,
            message=_coerce_text(message, fallback=rule_id),
            file=file_path,
            line=1,
            details=item.get("evidence"),
        ))
        findings[-1]["category"] = item.get("category")
        if item.get("evidence"):
            findings[-1]["evidence"] = item.get("evidence")
    findings.sort(key=_finding_sort_key)
    return findings


def build_sarif_from_trace_report(report: dict | None) -> dict[str, Any]:
    return build_sarif_document(trace_audit_findings(report))


def check_report_findings(reports: list[CheckReport]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for report in sorted(reports, key=lambda item: str(item.package.root)):
        task_path = str(report.package.root)
        for gate in report.gates:
            if gate.passed:
                continue
            findings.append(_row_finding(
                task=task_path,
                case=gate.name,
                rule_id=_static_rule_id(gate.name),
                level="error",
                message=gate.details or f"{gate.name} failed",
                file=str(Path(task_path) / "task.toml"),
                line=_parse_line(gate.details) or 1,
                details=gate.details,
            ))
    findings.sort(key=_finding_sort_key)
    return findings


def _rule_descriptor(rule_id: str, *, help_uri: str | None = None) -> dict[str, Any]:
    short = rule_id.split("/", 1)[-1]
    rule: dict[str, Any] = {
        "id": rule_id,
        "name": short.replace("-", " ").replace("_", " "),
        "shortDescription": {"text": rule_id},
        "fullDescription": {"text": f"honestenv rule {rule_id}"},
    }
    if help_uri:
        rule["helpUri"] = help_uri
    return rule


def _sarif_properties(finding: dict[str, Any]) -> dict[str, Any]:
    props: dict[str, Any] = {}
    for key in (
        "classification",
        "finding_scope",
        "confirmed_vuln",
        "probe_id",
        "reward",
        "evidence_dir",
        "task",
        "case",
        "category",
        "evidence",
    ):
        value = finding.get(key)
        if value is None:
            continue
        if isinstance(value, (str, bool, int, float)):
            props[key] = value
        else:
            props[key] = _coerce_text(value)
    return props


def build_sarif_document(
    findings: list[dict[str, Any]],
    *,
    tool_name: str = "honestenv",
) -> dict[str, Any]:
    rules_index: dict[str, dict[str, Any]] = {}
    for finding in findings:
        rule_id = finding["rule_id"]
        if rule_id not in rules_index:
            rules_index[rule_id] = _rule_descriptor(rule_id)

    sarif_results: list[dict[str, Any]] = []
    for finding in findings:
        uri, line = location_uri(finding)
        region: dict[str, Any] = {}
        if line is not None:
            region["startLine"] = line
        physical = {"artifactLocation": {"uri": uri}}
        if region:
            physical["region"] = region
        properties = _sarif_properties(finding)
        message_text = _coerce_text(finding.get("message"), fallback=finding["rule_id"])
        result: dict[str, Any] = {
            "ruleId": finding["rule_id"],
            "level": finding["level"],
            "message": {"text": message_text},
            "locations": [{"physicalLocation": physical}],
        }
        if properties:
            result["properties"] = properties
        sarif_results.append(result)

    rules_sorted = [rules_index[key] for key in sorted(rules_index)]

    return {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": tool_name,
                        "version": __version__,
                        "informationUri": "https://github.com/EZfan/honestenv",
                        "rules": rules_sorted,
                    }
                },
                "results": sarif_results,
            }
        ],
    }


def build_sarif_from_audit_state(state: dict | None) -> dict[str, Any]:
    return build_sarif_document(audit_state_findings(state))


def build_sarif_from_check_reports(reports: list[CheckReport]) -> dict[str, Any]:
    return build_sarif_document(check_report_findings(reports))


def write_sarif(path: Path, document: dict[str, Any]) -> None:
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")