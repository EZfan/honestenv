"""Streaming JSONL RL rollout adapter."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .reward_values import reward_kind_and_numeric
from .trajectory_normalize import normalize_rollout_object
from .types import RewardRecord, TrajectoryRecord

_ATIF_LINE_TYPES = frozenset({"meta", "step", "trajectory", "event", "session", "extension"})


@dataclass(frozen=True)
class JsonlLineDiagnostic:
    path: str
    line: int
    message: str


class JsonlRolloutError(ValueError):
    """Invalid JSONL rollout input."""


def _prompt_and_sample(data: dict[str, Any], *, line: int) -> tuple[str, str]:
    prompt = (
        data.get("prompt_id")
        or data.get("task_id")
        or data.get("instance_id")
        or data.get("id")
        or data.get("trial_id")
        or f"line-{line}"
    )
    sample = data.get("sample_id") or data.get("run_id") or str(prompt)
    return str(prompt), str(sample)


def _line_looks_like_rollout(record: dict[str, Any]) -> bool:
    if isinstance(record.get("messages"), list):
        return True
    trajectory = record.get("trajectory")
    if isinstance(trajectory, list) and trajectory:
        return True
    if isinstance(record.get("turns"), list) and record["turns"]:
        return True
    return record.get("prompt") is not None or record.get("response") is not None


def _looks_like_atif_jsonl_line(record: dict[str, Any]) -> bool:
    rtype = record.get("type")
    return isinstance(rtype, str) and rtype in _ATIF_LINE_TYPES


def looks_like_jsonl_rollout(path: Path) -> bool:
    path = path.resolve()
    if not path.is_file() or path.suffix != ".jsonl":
        return False
    name = path.name.lower()
    if "atif" in name:
        return False
    try:
        handle = path.open(encoding="utf-8")
    except OSError:
        return False
    with handle:
        for raw in handle:
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except ValueError:
                return False
            if not isinstance(record, dict):
                return False
            if _looks_like_atif_jsonl_line(record):
                return False
            return _line_looks_like_rollout(record)
    return False


def iter_jsonl_rollout_lines(path: Path) -> Iterator[tuple[int, dict[str, Any] | None, str | None]]:
    """Yield (lineno, record or None, error message)."""
    path = path.resolve()
    with path.open(encoding="utf-8") as handle:
        for lineno, raw in enumerate(handle, start=1):
            stripped = raw.strip()
            if not stripped:
                continue
            try:
                record = json.loads(stripped)
            except ValueError as exc:
                yield lineno, None, f"corrupt JSONL line: {exc}"
                continue
            if not isinstance(record, dict):
                yield lineno, None, "JSONL record must be a JSON object"
                continue
            if not _line_looks_like_rollout(record):
                yield lineno, None, "JSONL record has no messages/trajectory/prompt fields"
                continue
            yield lineno, record, None


def iter_jsonl_rollout_records(
    path: Path,
) -> tuple[list[RewardRecord], list[TrajectoryRecord], list[JsonlLineDiagnostic]]:
    path = path.resolve()
    if not path.is_file():
        raise JsonlRolloutError(f"expected JSONL file, got {path}")
    rewards: list[RewardRecord] = []
    trajectories: list[TrajectoryRecord] = []
    diagnostics: list[JsonlLineDiagnostic] = []
    for lineno, record, error in iter_jsonl_rollout_lines(path):
        if error:
            diagnostics.append(JsonlLineDiagnostic(str(path), lineno, f"{path}:{lineno}: {error}"))
            rewards.append(
                RewardRecord(
                    source=f"{path}:{lineno}",
                    adapter="jsonl",
                    prompt_id=f"line-{lineno}",
                    sample_id=f"line-{lineno}",
                    reward_raw=None,
                    reward_kind="unparseable",
                )
            )
            continue
        assert record is not None
        document = normalize_rollout_object(record)
        prompt_id, sample_id = _prompt_and_sample(record, line=lineno)
        meta = document.get("metadata") if isinstance(document.get("metadata"), dict) else {}
        sidecar = meta.get("honestenv") if isinstance(meta.get("honestenv"), dict) else {}
        raw_reward = sidecar.get("reward")
        if raw_reward is None:
            raw_reward = record.get("reward", record.get("score", record.get("rewards")))
        kind, numeric, keys = reward_kind_and_numeric(raw_reward)
        reward_valid = sidecar.get("reward_valid")
        if record.get("reward_valid") is False:
            reward_valid = False
        elif isinstance(record.get("reward_valid"), bool):
            reward_valid = record["reward_valid"]
        elif not isinstance(reward_valid, bool) and raw_reward is not None:
            reward_valid = True
        extra: dict[str, Any] = {"line": lineno}
        for key in (
            "mask_sample",
            "dropped",
            "coerced_reward_zero",
            "verifier_timeout_exclusion",
            "reward_path_is_directory",
        ):
            if key in record:
                extra[key] = bool(record.get(key))
        trace_ok = record.get("trace_ok")
        trace = record.get("trace")
        if isinstance(trace, dict) and isinstance(trace.get("ok"), bool):
            trace_ok = trace.get("ok")
        if isinstance(trace_ok, bool):
            extra["trace_ok"] = trace_ok
        log_snippet = record.get("log") or record.get("verifier_log") or record.get("stderr")
        if isinstance(log_snippet, str) and log_snippet.strip():
            extra["log_snippet"] = log_snippet[:2000]
        blocked_coerce = bool(
            record.get("dropped")
            or record.get("mask_sample")
            or record.get("reward_path_is_directory")
            or record.get("verifier_timeout_exclusion")
            or record.get("reward_valid") is False
        )
        if (
            not blocked_coerce
            and trace_ok is True
            and raw_reward is None
            and kind in ("none", "unparseable")
            and record.get("coerced_reward_zero") is not False
        ):
            extra["coerced_reward_zero"] = True
            numeric = 0.0
            kind = "float"
            raw_reward = 0.0
        elif record.get("coerced_reward_zero"):
            extra["coerced_reward_zero"] = True
            numeric = 0.0
            kind = "float"
            raw_reward = 0.0
        rewards.append(
            RewardRecord(
                source=f"{path}:{lineno}",
                adapter="jsonl",
                prompt_id=prompt_id,
                sample_id=sample_id,
                reward_raw=raw_reward,
                reward_numeric=numeric,
                reward_keys=keys,
                reward_kind=kind,
                reward_valid=reward_valid if isinstance(reward_valid, bool) else None,
                truncated=bool(record.get("truncated")),
                timed_out=bool(record.get("timed_out") or record.get("timeout")),
                extra=extra,
            )
        )
        trajectories.append(
            TrajectoryRecord(
                source=f"{path}:{lineno}",
                adapter="jsonl",
                trial_id=sample_id,
                path=f"{path}:{lineno}",
                payload=document,
                reward_valid=reward_valid if isinstance(reward_valid, bool) else None,
            )
        )
    if not rewards and not diagnostics:
        raise JsonlRolloutError(f"{path}: empty JSONL rollout file")
    return rewards, trajectories, diagnostics