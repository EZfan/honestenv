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


def _parse_line(details: str) -> int | None:
    if not details:
        return None
    for pattern in _LINE_PATTERNS:
        match = pattern.search(details)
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
        finding.get("message") or "",
        finding.get("task") or "",
        finding.get("case") or "",
    )


def location_uri(finding: dict[str, Any]) -> tuple[str, int | None]:
    file_path = finding.get("file")
    if file_path:
        path = Path(file_path)
        uri = path.as_uri() if path.is_absolute() else f"file://{path.as_posix()}"
        return uri, finding.get("line")
    task = finding.get("task")
    if task:
        uri = f"file://{Path(task).as_posix()}/task.toml"
        return uri, 1
    return "file:///task.toml", 1


def format_annotation_message(finding: dict[str, Any]) -> str:
    parts = [finding.get("message") or finding.get("rule_id") or "honestenv finding"]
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
        "message": message,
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
        task_path = next((path for path in task_paths if Path(path).name == task), None) or task
        classification = row.get("classification")
        scope = row.get("finding_scope")
        reward = row.get("reward")
        if reward is None and isinstance(row.get("rewards"), list) and row["rewards"]:
            reward = row["rewards"][-1]
        details = row.get("details") or row.get("reason") or ""
        passed = row.get("passed")

        if classification:
            if classification in ("clean", "passed") or passed is True:
                continue
            if classification in ("partial_reward_review",) or classification in (
                "confirmed_vuln",
                "oracle_fails",
                "env_broken",
                "build_failed",
                "image_unavailable",
                "unsupported",
                "timeout",
            ) or passed is False:
                level = _runtime_level(classification, scope)
                message = details or classification
                findings.append(_row_finding(
                    task=task_path,
                    case=case or key,
                    rule_id=_runtime_rule_id(classification),
                    level=level,
                    message=message,
                    classification=classification,
                    finding_scope=scope,
                    reward=float(reward) if reward is not None else None,
                    evidence_dir=row.get("evidence_dir"),
                    line=_parse_line(str(details)),
                ))
            continue

        if row.get("status") == "checked" and passed is False:
            gate = case or "check"
            findings.append(_row_finding(
                task=task_path,
                case=gate,
                rule_id=_static_rule_id(gate),
                level="error",
                message=details or f"{gate} failed",
                file=str(Path(task_path) / "task.toml"),
                line=_parse_line(str(details)) or 1,
                details=str(details),
            ))
        elif row.get("status") in ("error", "timeout"):
            gate = case or "check"
            findings.append(_row_finding(
                task=task_path,
                case=gate,
                rule_id=_static_rule_id(gate),
                level="error",
                message=details or row.get("status", "error"),
                file=str(Path(task_path) / "task.toml"),
                line=1,
                details=str(details),
            ))

    findings.sort(key=_finding_sort_key)
    return findings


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
        properties = {
            key: finding[key]
            for key in (
                "classification",
                "finding_scope",
                "confirmed_vuln",
                "probe_id",
                "reward",
                "evidence_dir",
                "task",
                "case",
            )
            if finding.get(key) is not None
        }
        result: dict[str, Any] = {
            "ruleId": finding["rule_id"],
            "level": finding["level"],
            "message": {"text": finding.get("message") or finding["rule_id"]},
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