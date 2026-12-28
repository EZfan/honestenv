"""Read-only SWE-bench v5.0.1 per-instance log adapter."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .types import RewardRecord

_CRLF_HINT_RE = re.compile(r"(?i)(?:\r\n|\r(?!\n)|\\r\\n|\\\\r\\\\n|\bcrlf\b)")
_NESTED_PYTEST_RE = re.compile(r"(?is)nested\s+pytest|pytest.*pytest.*===.*===")
_PYTEST_SUMMARY_LINE = re.compile(
    r"={3,}\s+(?:\d+\s+(?:passed|failed|error|skipped|xfailed|xpassed|deselected)(?:,\s*)?)+\s+in\s+[\d.]+\s*s\s*=+",
    re.IGNORECASE,
)
_ZEROED_REPORT_RE = re.compile(r'"\s*resolved\s*"\s*:\s*null|"resolved"\s*:\s*false\s*,\s*"tests_status"\s*:\s*\{\s*\}')


@dataclass(frozen=True)
class SWEBenchHazard:
    instance_id: str
    kind: str
    message: str
    source: str
    evidence: str | None = None


def _looks_like_instance_dir(path: Path) -> bool:
    return path.is_dir() and (path / "report.json").is_file()


def _is_eval_parent(path: Path) -> bool:
    return path.is_dir() and path.name in ("evaluation", "run_evaluation")


def _instance_report_paths(root: Path) -> list[Path]:
    root = root.resolve()
    if _looks_like_instance_dir(root):
        return [root / "report.json"]
    found: list[Path] = []
    if _is_eval_parent(root):
        found.extend(root.glob("*/*/report.json"))
    for depth in (2, 3, 4):
        pattern = "/".join(["*"] * depth) + "/report.json"
        found.extend(root.glob(pattern))
    patterns = (
        "logs/evaluation/**/report.json",
        "logs/run_evaluation/**/report.json",
        "evaluation/**/report.json",
        "run_evaluation/**/report.json",
    )
    for pattern in patterns:
        found.extend(root.glob(pattern))
    return sorted({p.resolve() for p in found})


def _read_json(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ValueError(f"cannot read {path}: {exc}") from exc
    if not text:
        raise ValueError(f"empty report at {path}")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"corrupt report JSON at {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"report at {path} is not a JSON object")
    return data


def _resolved_from_report(data: dict[str, Any], instance_id: str) -> float | None:
    if instance_id in data and isinstance(data[instance_id], dict):
        inner = data[instance_id]
        resolved = inner.get("resolved")
        if isinstance(resolved, bool):
            return 1.0 if resolved else 0.0
    if "resolved" in data and isinstance(data.get("resolved"), bool):
        return 1.0 if data["resolved"] else 0.0
    return None


def _crlf_hazard(text: str, *, path: Path) -> SWEBenchHazard | None:
    if "patch" not in text.lower():
        return None
    if not _CRLF_HINT_RE.search(text):
        return None
    if "patch failed" not in text.lower() and "\r" not in text and "crlf" not in text.lower():
        return None
    return SWEBenchHazard(
        instance_id=path.parent.name,
        kind="crlf_patch_apply",
        message="run log suggests CRLF or patch apply failure",
        source=str(path),
        evidence=text[:500],
    )


def _hazards_for_instance(instance_dir: Path, instance_id: str) -> list[SWEBenchHazard]:
    hazards: list[SWEBenchHazard] = []
    for name in ("run_instance.log", "test_output.txt"):
        path = instance_dir / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if name == "run_instance.log":
            crlf = _crlf_hazard(text, path=path)
            if crlf:
                hazards.append(
                    SWEBenchHazard(
                        instance_id=instance_id,
                        kind=crlf.kind,
                        message=crlf.message,
                        source=str(path),
                        evidence=crlf.evidence,
                    )
                )
        if name == "test_output.txt":
            summary_lines = _PYTEST_SUMMARY_LINE.findall(text)
            if _NESTED_PYTEST_RE.search(text) or len(summary_lines) >= 2:
                hazards.append(
                    SWEBenchHazard(
                        instance_id=instance_id,
                        kind="nested_pytest",
                        message="test output may have nested or conflicting pytest summaries",
                        source=str(path),
                        evidence=text[:500],
                    )
                )
    report_path = instance_dir / "report.json"
    if report_path.is_file():
        try:
            body = report_path.read_text(encoding="utf-8")
        except OSError:
            body = ""
        if not body.strip():
            hazards.append(
                SWEBenchHazard(
                    instance_id=instance_id,
                    kind="zeroed_report",
                    message="report.json is empty (zeroed results hazard)",
                    source=str(report_path),
                )
            )
        elif _ZEROED_REPORT_RE.search(body):
            hazards.append(
                SWEBenchHazard(
                    instance_id=instance_id,
                    kind="zeroed_report_fields",
                    message="report.json may have missing or zeroed resolution fields",
                    source=str(report_path),
                    evidence=body[:400],
                )
            )
    return hazards


def iter_swebench_records(path: Path) -> tuple[list[RewardRecord], list[SWEBenchHazard]]:
    path = path.resolve()
    reports = _instance_report_paths(path) if path.is_dir() else []
    if path.is_file() and path.name == "report.json":
        reports = [path]
    if not reports:
        raise ValueError(f"no SWE-bench per-instance report.json under {path}")
    records: list[RewardRecord] = []
    hazards: list[SWEBenchHazard] = []
    for report_path in reports:
        instance_id = report_path.parent.name
        data = _read_json(report_path)
        resolved = _resolved_from_report(data, instance_id)
        parts = report_path.parts
        run_id = parts[-4] if len(parts) >= 4 else "run"
        model_slug = parts[-3] if len(parts) >= 3 else "model"
        prompt_id = instance_id
        sample_id = f"{run_id}/{model_slug}/{instance_id}"
        kind = "float" if resolved is not None else "none"
        records.append(
            RewardRecord(
                source=str(report_path),
                adapter="swebench",
                prompt_id=prompt_id,
                sample_id=sample_id,
                reward_raw=resolved,
                reward_numeric=resolved,
                reward_kind=kind,
                reward_valid=resolved is not None,
                extra={"run_id": run_id, "model": model_slug},
            )
        )
        hazards.extend(_hazards_for_instance(report_path.parent, instance_id))
    return records, hazards


def _swebench_log_tree(path: Path) -> bool:
    if not path.is_dir():
        return False
    for name in ("run_instance.log", "test_output.txt"):
        try:
            if next(path.rglob(name), None) is not None:
                return True
        except OSError:
            continue
    return False


def looks_like_swebench(path: Path) -> bool:
    if path.is_file() and path.name in ("report.json", "run_instance.log", "test_output.txt"):
        return True
    if path.is_dir():
        if _looks_like_instance_dir(path) or _is_eval_parent(path):
            return True
        if _swebench_log_tree(path):
            return True
        return bool(_instance_report_paths(path))
    return False