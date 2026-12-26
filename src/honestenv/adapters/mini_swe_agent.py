"""Read-only mini-swe-agent and SWE-agent trajectory adapters."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .reward_values import reward_kind_and_numeric
from .trajectory_normalize import normalize_rollout_object
from .types import RewardRecord, TrajectoryRecord

_TRAJ_SUFFIXES = (".traj.json", ".traj")


@dataclass(frozen=True)
class TrajectoryLoadDiagnostic:
    path: str
    line: int | None
    message: str


class MiniSWETrajectoryError(ValueError):
    """Corrupt or unreadable mini-swe-agent / SWE-agent trajectory."""


def _read_text(path: Path, *, max_bytes: int = 8_000_000) -> str:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise MiniSWETrajectoryError(f"cannot read {path}: {exc}") from exc
    if len(data) > max_bytes:
        data = data[:max_bytes]
    return data.decode("utf-8", errors="replace")


def _parse_json_object(path: Path, text: str) -> dict[str, Any]:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise MiniSWETrajectoryError(f"{path}: corrupt JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise MiniSWETrajectoryError(f"{path}: trajectory root must be a JSON object")
    return payload


def _looks_like_mini_swe_payload(data: dict[str, Any]) -> bool:
    if isinstance(data.get("messages"), list):
        return True
    trajectory = data.get("trajectory")
    if isinstance(trajectory, list) and trajectory:
        first = trajectory[0]
        if isinstance(first, dict) and any(key in first for key in ("action", "observation", "thought")):
            return True
    trajectory_format = data.get("trajectory_format")
    if isinstance(trajectory_format, str) and "mini-swe" in trajectory_format.lower():
        return True
    if isinstance(trajectory_format, str) and "swe-agent" in trajectory_format.lower():
        return True
    info = data.get("info")
    return bool(
        isinstance(info, dict)
        and any(key in info for key in ("exit_status", "submission", "model_stats"))
        and (isinstance(data.get("messages"), list) or isinstance(data.get("trajectory"), list))
    )


def looks_like_mini_swe_agent(path: Path) -> bool:
    path = path.resolve()
    if path.is_file():
        lower = path.name.lower()
        if any(lower.endswith(suffix) for suffix in _TRAJ_SUFFIXES):
            return True
        if path.suffix == ".json":
            try:
                data = json.loads(_read_text(path, max_bytes=256_000))
            except (MiniSWETrajectoryError, json.JSONDecodeError):
                return False
            return isinstance(data, dict) and _looks_like_mini_swe_payload(data)
    if path.is_dir():
        for pattern in ("**/*.traj.json", "**/*.traj"):
            if any(path.glob(pattern)):
                return True
    return False


def discover_mini_swe_paths(path: Path) -> list[Path]:
    path = path.resolve()
    if path.is_file() and looks_like_mini_swe_agent(path):
        return [path]
    if not path.is_dir():
        return []
    found: list[Path] = []
    for pattern in ("**/*.traj.json", "**/*.traj", "**/*.json"):
        for candidate in path.glob(pattern):
            if candidate.is_file() and looks_like_mini_swe_agent(candidate):
                found.append(candidate.resolve())
    return sorted(set(found))


def load_mini_swe_document(path: Path) -> dict[str, Any]:
    path = path.resolve()
    text = _read_text(path)
    if not text.strip():
        raise MiniSWETrajectoryError(f"{path}: empty trajectory file")
    payload = _parse_json_object(path, text)
    if not _looks_like_mini_swe_payload(payload):
        raise MiniSWETrajectoryError(f"{path}: unrecognized mini-swe-agent / SWE-agent trajectory")
    info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
    agent_name = "mini-swe-agent"
    trajectory_format = str(payload.get("trajectory_format") or "")
    if "swe-agent" in trajectory_format.lower() or (
        isinstance(payload.get("trajectory"), list)
        and payload["trajectory"]
        and isinstance(payload["trajectory"][0], dict)
        and "action" in payload["trajectory"][0]
    ):
        agent_name = "swe-agent"
    elif isinstance(info.get("agent_name"), str):
        agent_name = info["agent_name"]
    document = normalize_rollout_object(payload, agent_name=agent_name)
    document.setdefault("agent", {"name": agent_name, "version": "1"})
    return document


def iter_mini_swe_records(
    path: Path,
) -> tuple[list[RewardRecord], list[TrajectoryRecord], list[TrajectoryLoadDiagnostic]]:
    paths = discover_mini_swe_paths(path)
    if not paths and path.is_file():
        paths = [path.resolve()]
    if not paths:
        raise MiniSWETrajectoryError(f"no mini-swe-agent trajectories under {path}")
    rewards: list[RewardRecord] = []
    trajectories: list[TrajectoryRecord] = []
    diagnostics: list[TrajectoryLoadDiagnostic] = []
    for traj_path in paths:
        try:
            document = load_mini_swe_document(traj_path)
        except MiniSWETrajectoryError as exc:
            diagnostics.append(TrajectoryLoadDiagnostic(str(traj_path), None, str(exc)))
            continue
        meta = document.get("metadata") if isinstance(document.get("metadata"), dict) else {}
        sidecar = meta.get("honestenv") if isinstance(meta.get("honestenv"), dict) else {}
        prompt_id = str(sidecar.get("task_id") or traj_path.stem)
        sample_id = prompt_id
        raw_reward = sidecar.get("reward")
        kind, numeric, keys = reward_kind_and_numeric(raw_reward)
        reward_valid = sidecar.get("reward_valid")
        if not isinstance(reward_valid, bool):
            reward_valid = None
        rewards.append(
            RewardRecord(
                source=str(traj_path),
                adapter="mini-swe-agent",
                prompt_id=prompt_id,
                sample_id=sample_id,
                reward_raw=raw_reward,
                reward_numeric=numeric,
                reward_keys=keys,
                reward_kind=kind,
                reward_valid=reward_valid,
                unsubmitted=sidecar.get("submission") in (None, "", {}),
                extra={"exit_status": sidecar.get("exit_status")},
            )
        )
        trajectories.append(
            TrajectoryRecord(
                source=str(traj_path),
                adapter="mini-swe-agent",
                trial_id=sample_id,
                path=str(traj_path),
                payload=document,
                reward_valid=reward_valid,
            )
        )
    return rewards, trajectories, diagnostics