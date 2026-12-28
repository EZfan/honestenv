"""OpenAI verifiers-style traces.jsonl adapter for rl-gate."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .jsonl_rollout import JsonlLineDiagnostic, JsonlRolloutError
from .reward_values import reward_kind_and_numeric
from .trajectory_normalize import normalize_rollout_object
from .types import RewardRecord, TrajectoryRecord


def looks_like_verifiers(path: Path) -> bool:
    path = path.resolve()
    if not path.is_file() or path.suffix != ".jsonl":
        return False
    name = path.name.lower()
    if name != "traces.jsonl" and "traces" not in name:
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
            if "mask_sample" in record:
                return True
            if record.get("verifier_timeout_exclusion") is not None:
                return True
            if record.get("coerced_reward_zero") is not None and isinstance(record.get("trace"), dict):
                return True
            trace = record.get("trace")
            if (
                name == "traces.jsonl"
                and isinstance(trace, dict)
                and "ok" in trace
                and not isinstance(record.get("messages"), list)
            ):
                return True
            return False
    return False


def _reward_from_trace(record: dict[str, Any]) -> Any:
    if "reward" in record:
        return record.get("reward")
    trace = record.get("trace")
    if isinstance(trace, dict):
        if "reward" in trace:
            return trace.get("reward")
        scores = trace.get("scores")
        if isinstance(scores, dict):
            return scores.get("reward", scores.get("score"))
    return record.get("score")


def _iter_verifiers_lines(path: Path):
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
            yield lineno, record, None


def iter_verifiers_records(
    path: Path,
) -> tuple[list[RewardRecord], list[TrajectoryRecord], list[JsonlLineDiagnostic]]:
    path = path.resolve()
    if not path.is_file():
        raise JsonlRolloutError(f"expected traces.jsonl file, got {path}")
    rewards: list[RewardRecord] = []
    trajectories: list[TrajectoryRecord] = []
    diagnostics: list[JsonlLineDiagnostic] = []
    for lineno, record, error in _iter_verifiers_lines(path):
        if error or record is None:
            message = error or "missing record"
            diagnostics.append(JsonlLineDiagnostic(str(path), lineno, f"{path}:{lineno}: {message}"))
            rewards.append(
                RewardRecord(
                    source=f"{path}:{lineno}",
                    adapter="verifiers",
                    prompt_id=f"line-{lineno}",
                    sample_id=f"line-{lineno}",
                    reward_raw=None,
                    reward_kind="unparseable",
                )
            )
            continue
        prompt_id = str(
            record.get("prompt_id")
            or record.get("task_id")
            or record.get("instance_id")
            or record.get("id")
            or f"line-{lineno}"
        )
        sample_id = str(record.get("sample_id") or record.get("run_id") or prompt_id)
        trace = record.get("trace") if isinstance(record.get("trace"), dict) else {}
        raw_reward = _reward_from_trace(record)
        kind, numeric, keys = reward_kind_and_numeric(raw_reward)
        trace_ok = trace.get("ok") if isinstance(trace.get("ok"), bool) else None
        if trace_ok is None and isinstance(record.get("trace_ok"), bool):
            trace_ok = record["trace_ok"]
        extra: dict[str, Any] = {
            "line": lineno,
            "mask_sample": bool(record.get("mask_sample")),
            "dropped": bool(record.get("dropped")),
            "coerced_reward_zero": bool(record.get("coerced_reward_zero")),
            "verifier_timeout_exclusion": bool(record.get("verifier_timeout_exclusion")),
            "reward_path_is_directory": bool(record.get("reward_path_is_directory")),
            "trace_ok": trace_ok,
        }
        if trace:
            extra["trace"] = {"ok": trace_ok} if trace_ok is not None else {}
        log_snippet = record.get("log") or record.get("stderr") or trace.get("log")
        if isinstance(log_snippet, str) and log_snippet.strip():
            extra["log_snippet"] = log_snippet[:2000]
        blocked_coerce = bool(
            record.get("dropped")
            or record.get("mask_sample")
            or record.get("reward_path_is_directory")
            or record.get("verifier_timeout_exclusion")
            or record.get("reward_valid") is False
        )
        coerced = bool(record.get("coerced_reward_zero"))
        if (
            not blocked_coerce
            and trace_ok is True
            and raw_reward is None
            and kind in ("none", "unparseable")
        ):
            coerced = True
            extra["coerced_reward_zero"] = True
        if coerced:
            numeric = 0.0
            kind = "float"
            raw_reward = 0.0
        reward_valid: bool | None
        if record.get("reward_valid") is False:
            reward_valid = False
        elif isinstance(record.get("reward_valid"), bool):
            reward_valid = record["reward_valid"]
        else:
            reward_valid = trace_ok if isinstance(trace_ok, bool) else None
        rewards.append(
            RewardRecord(
                source=f"{path}:{lineno}",
                adapter="verifiers",
                prompt_id=prompt_id,
                sample_id=sample_id,
                reward_raw=raw_reward,
                reward_numeric=numeric,
                reward_keys=keys,
                reward_kind=kind,
                truncated=bool(record.get("truncated")),
                timed_out=bool(record.get("timed_out") or record.get("timeout")),
                reward_valid=reward_valid,
                extra=extra,
            )
        )
        document = normalize_rollout_object(record)
        trajectories.append(
            TrajectoryRecord(
                source=f"{path}:{lineno}",
                adapter="verifiers",
                trial_id=sample_id,
                path=f"{path}:{lineno}",
                payload=document,
                reward_valid=reward_valid,
            )
        )
    if not rewards and not diagnostics:
        raise JsonlRolloutError(f"{path}: empty verifiers traces file")
    return rewards, trajectories, diagnostics