"""Markdown summaries for honestenv check reports."""

from __future__ import annotations

from ..types import CheckReport


def render_check_markdown(reports: list[CheckReport]) -> str:
    lines = ["# honestenv check", ""]
    for report in reports:
        status = "passed" if report.passed else "failed"
        lines.append(f"## `{report.package.root}` — {status}")
        lines.append("")
        lines.append("| Gate | Status | Details |")
        lines.append("|---|---|---|")
        for gate in report.gates:
            details = (gate.details or "").replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {gate.name} | {'ok' if gate.passed else 'fail'} | {details} |")
        lines.append("")
    if not reports:
        lines.append("No tasks were checked.")
        lines.append("")
    return "\n".join(lines)