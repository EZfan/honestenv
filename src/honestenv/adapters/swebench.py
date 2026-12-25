"""Read-only SWE-bench v5.0.1 per-instance log adapter."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .types import RewardRecord

_CRLF_PATCH_RE = re.compile(r"(?i)patch failed|\\\r\\n|\r\n|CRLF")
_NESTED_PYTEST_RE = re.compile(r"(?i)nested pytest|summary mismatch|short test summary")
_ZEROED_REPORT_RE = re.compile(r'"\s*resolved\s*"\s*:\s*null|"resolved"\s*:\s*false\s*,\s*"tests_status"\s*:\s*\{\s*\}')


@dataclass(frozen=True)
class SWEBenchHazard:
    instance_id: str
    kind: str
    message: str
    evidence: str | None = None


def _instance_report_paths(root: Path) -> list[Path]:
    patterns = (
        "logs/evaluation/**/report.json",
        "logs/run_evaluation/**/report.json",
    )
    found: list[Path] = []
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


def _hazards_for_instance(instance_dir: Path, instance_id: str) -> list[SWEBenchHazard]:
    hazards: list[SWEBenchHazard] = []
    for name, kind in (("run_instance.log", "run_log"), ("test_output.txt", "test_output")):
        path = instance_dir / name
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if _CRLF_PATCH_RE.search(text) and "patch" in text.lower():
            hazards.append(
                SWEBenchHazard(
                    instance_id=instance_id,
                    kind="crlf_patch_apply",
                    message="run log suggests CRLF or patch apply failure",
                    evidence=text[:500],
                )
            )
        if _NESTED_PYTEST_RE.search(text):
            hazards.append(
                SWEBenchHazard(
                    instance_id=instance_id,
                    kind="nested_pytest",
                    message="test output may have nested pytest summary mismatch",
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
                )
            )
        elif _ZEROED_REPORT_RE.search(body):
            hazards.append(
                SWEBenchHazard(
                    instance_id=instance_id,
                    kind="zeroed_report_fields",
                    message="report.json may have missing or zeroed resolution fields",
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
        run_id = report_path.parts[-4] if len(report_path.parts) >= 4 else "run"
        model_slug = report_path.parts[-3] if len(report_path.parts) >= 3 else "model"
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


def looks_like_swebench(path: Path) -> bool:
    if path.is_file() and path.name == "report.json":
        return "evaluation" in path.parts or "run_evaluation" in path.parts
    if path.is_dir():
        return bool(_instance_report_paths(path))
    return False