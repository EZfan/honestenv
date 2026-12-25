"""Harbor trial directory adapter for rl-gate."""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Iterator

from ..trace_audit import (
    _load_atif_document,
    _read_text,
    _reward_from_result,
    discover_harbor_trials,
)

from .types import RewardRecord, TrajectoryRecord

_TIMEOUT_RE = re.compile(
    r"(?i)(?:agent|verifier|environmentstart|trial)timeouterror|"
    r"(?:trial|agent|verifier)\s+timed\s+out\b|truncat",
)


def _trial_sample_id(trial_dir: Path) -> str:
    return trial_dir.name


def _prompt_id(result: dict[str, Any], trial_dir: Path) -> str:
    for key in ("task_name", "task_id", "package_name", "trial_name"):
        value = result.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    config = result.get("config")
    if isinstance(config, dict):
        for key in ("task_name", "task_id"):
            value = config.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return trial_dir.name


def _output_hash_from_trial(trial_dir: Path) -> str | None:
    traj = trial_dir / "agent" / "trajectory.json"
    if not traj.is_file():
        return None
    try:
        raw = traj.read_bytes()
    except OSError:
        return None
    return hashlib.sha256(raw).hexdigest()


def _reward_kind_and_numeric(raw: Any) -> tuple[str, float | None, tuple[str, ...] | None]:
    if raw is None:
        return "none", None, None
    if isinstance(raw, bool):
        return "bool", None, None
    if type(raw) is int:
        if not math.isfinite(float(raw)):
            return "non_finite", None, None
        return "int", float(raw), None
    if type(raw) is float:
        if not math.isfinite(raw):
            return "non_finite", None, None
        return "float", raw, None
    if isinstance(raw, str):
        stripped = raw.strip().lower()
        if stripped in ("nan", "+inf", "-inf", "inf", "infinity"):
            return "non_finite", None, None
        try:
            value = float(stripped)
        except ValueError:
            return "unparseable", None, None
        if not math.isfinite(value):
            return "non_finite", None, None
        return "float", value, None
    if isinstance(raw, dict):
        keys = tuple(sorted(str(k) for k in raw.keys()))
        numeric: float | None = None
        if "reward" in raw:
            _, numeric, _ = _reward_kind_and_numeric(raw.get("reward"))
        elif "score" in raw:
            _, numeric, _ = _reward_kind_and_numeric(raw.get("score"))
        return "dict", numeric, keys
    return "other", None, None


def _read_verifier_reward_struct(trial_dir: Path) -> tuple[Any, str | None]:
    verifier = trial_dir / "verifier"
    if not verifier.is_dir():
        return None, None
    json_path = verifier / "reward.json"
    if json_path.is_file():
        try:
            return json.loads(json_path.read_text(encoding="utf-8")), str(json_path)
        except (OSError, ValueError):
            return "UNPARSEABLE", str(json_path)
    txt_path = verifier / "reward.txt"
    if txt_path.is_file():
        return txt_path.read_text(encoding="utf-8"), str(txt_path)
    return None, None


def _signals_from_logs(trial_dir: Path, result: dict[str, Any]) -> tuple[bool, bool, bool]:
    harness = _read_text(trial_dir / "trial.log")
    combined = harness
    agent_dir = trial_dir / "agent"
    if agent_dir.is_dir():
        for path in sorted(agent_dir.glob("*.txt")):
            combined += "\n" + _read_text(path)
    truncated = "truncat" in combined.lower()
    timed_out = bool(_TIMEOUT_RE.search(combined))
    exception_info = result.get("exception_info")
    if exception_info:
        text = json.dumps(exception_info) if isinstance(exception_info, dict) else str(exception_info)
        if _TIMEOUT_RE.search(text):
            timed_out = True
    agent_result = result.get("agent_result")
    if isinstance(agent_result, dict):
        status = str(agent_result.get("status") or "").lower()
        if status in ("timeout", "truncated", "max_tokens"):
            timed_out = True
            if "trunc" in status:
                truncated = True
    unsubmitted = result.get("reward_valid") is False and not (trial_dir / "verifier" / "reward.txt").is_file()
    if isinstance(agent_result, dict) and agent_result.get("submitted") is False:
        unsubmitted = True
    return truncated, timed_out, unsubmitted


def iter_harbor_records(path: Path) -> tuple[list[RewardRecord], list[TrajectoryRecord]]:
    trials = discover_harbor_trials(path)
    rewards: list[RewardRecord] = []
    trajectories: list[TrajectoryRecord] = []
    for trial_dir in trials:
        result_path = trial_dir / "result.json"
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(result, dict):
            result = {}
        prompt = _prompt_id(result, trial_dir)
        sample = _trial_sample_id(trial_dir)
        harbor_reward, reward_valid = _reward_from_result(result)
        verifier_raw, verifier_path = _read_verifier_reward_struct(trial_dir)
        raw: Any = verifier_raw if verifier_raw is not None else harbor_reward
        if verifier_raw is None and harbor_reward is not None:
            raw = harbor_reward
        kind, numeric, keys = _reward_kind_and_numeric(raw)
        if kind == "unparseable" or raw == "UNPARSEABLE":
            kind = "unparseable"
        truncated, timed_out, unsubmitted = _signals_from_logs(trial_dir, result)
        source = str(trial_dir)
        rewards.append(
            RewardRecord(
                source=source,
                adapter="harbor",
                prompt_id=prompt,
                sample_id=sample,
                reward_raw=raw,
                reward_numeric=numeric if kind != "non_finite" else numeric,
                reward_keys=keys,
                reward_kind=kind,
                truncated=truncated,
                timed_out=timed_out,
                unsubmitted=unsubmitted,
                reward_valid=result.get("reward_valid") if isinstance(result.get("reward_valid"), bool) else reward_valid,
                output_hash=_output_hash_from_trial(trial_dir),
                extra={"verifier_path": verifier_path} if verifier_path else {},
            )
        )
        traj_path = trial_dir / "agent" / "trajectory.json"
        if traj_path.is_file():
            for doc in _load_atif_document(traj_path):
                meta = doc.get("metadata") if isinstance(doc.get("metadata"), dict) else {}
                agent = doc.get("agent") if isinstance(doc.get("agent"), dict) else {}
                eos = meta.get("eos_token") or agent.get("eos_token")
                turn_end = meta.get("chat_template_turn_end") or meta.get("turn_end_token")
                trainable = meta.get("trainable_assistant_tokens")
                if trainable is None and isinstance(meta.get("training"), dict):
                    trainable = meta["training"].get("trainable_assistant_tokens")
                trajectories.append(
                    TrajectoryRecord(
                        source=source,
                        adapter="harbor",
                        trial_id=sample,
                        path=str(traj_path),
                        payload=doc,
                        tokenizer_eos=str(eos) if eos else None,
                        chat_turn_end=str(turn_end) if turn_end else None,
                        requires_logprobs=bool(meta.get("requires_logprobs") or meta.get("on_policy_logprobs")),
                        trainable_assistant_tokens=int(trainable) if trainable is not None else None,
                        reward_valid=result.get("reward_valid") if isinstance(result.get("reward_valid"), bool) else None,
                    )
                )
    return rewards, trajectories


def looks_like_harbor(path: Path) -> bool:
    try:
        return bool(discover_harbor_trials(path))
    except ValueError:
        return False