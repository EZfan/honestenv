"""Strict ATIF loader for rl-gate (fails loud on corrupt JSONL lines)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..trace_audit import _ATIF_V1_MARKERS, _read_text


def load_atif_for_rl_gate(path: Path) -> tuple[list[dict[str, Any]], list[str]]:
    """Load ATIF v1 JSON or JSONL; collect trajectory ids from record-level trajectories."""
    text = _read_text(path)
    errors: list[str] = []
    if not text.strip():
        return [], errors
    if path.suffix == ".json" or path.name.endswith(".json"):
        try:
            data = json.loads(text)
        except ValueError as exc:
            return [], [f"{path}: corrupt JSON: {exc}"]
        if isinstance(data, dict) and _ATIF_V1_MARKERS <= set(data):
            return [data], errors
        return [], [f"{path}: unrecognized ATIF JSON trajectory"]

    steps: list[dict[str, Any]] = []
    agent: dict[str, Any] | None = None
    schema_version = None
    trajectory_ids: set[str] = set()
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        try:
            record = json.loads(stripped)
        except ValueError as exc:
            errors.append(f"{path}:{lineno}: corrupt JSONL line: {exc}")
            continue
        if not isinstance(record, dict):
            errors.append(f"{path}:{lineno}: JSONL record must be an object")
            continue
        rtype = record.get("type")
        if rtype == "meta":
            meta = record.get("meta")
            if isinstance(meta, dict):
                schema_version = meta.get("schema_version")
        elif rtype == "step" and isinstance(record.get("step"), dict):
            steps.append(record["step"])
        elif rtype == "trajectory":
            for key in ("trajectory_id",):
                if record.get(key):
                    trajectory_ids.add(str(record[key]))
            traj = record.get("trajectory")
            if isinstance(traj, dict):
                if traj.get("trajectory_id"):
                    trajectory_ids.add(str(traj["trajectory_id"]))
                nested_steps = traj.get("steps")
                if isinstance(nested_steps, list):
                    steps.extend(item for item in nested_steps if isinstance(item, dict))
        elif isinstance(record.get("steps"), list):
            steps.extend(item for item in record["steps"] if isinstance(item, dict))
        if isinstance(record.get("agent"), dict):
            agent = record["agent"]
    if errors:
        return [], errors
    if not steps and not agent and not trajectory_ids:
        return [], [f"{path}: empty or unrecognized ATIF JSONL"]
    document: dict[str, Any] = {
        "schema_version": schema_version,
        "agent": agent or {},
        "steps": steps,
        "known_trajectory_ids": sorted(trajectory_ids),
    }
    return [document], errors