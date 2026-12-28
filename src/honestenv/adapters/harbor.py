"""Harbor trial directory adapter for rl-gate."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from ..trace_audit import _read_text, _reward_from_result, discover_harbor_trials
from .atif_loader import load_atif_for_rl_gate
from .reward_values import reward_kind_and_numeric, verifier_txt_json_equivalent
from .types import RewardRecord, TrajectoryRecord

_TIMEOUT_RE = re.compile(
    r"(?i)(?:agent|verifier|environmentstart|trial)timeouterror|"
    r"(?:trial|agent|verifier)\s+timed\s+out\b|truncat",
)

_TRAJECTORY_NAMES = ("trajectory.json", "trajectory.atif.jsonl")


class HarborTrialLoadError(ValueError):
    """Corrupt or unreadable Harbor trial artifact."""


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
    parts: list[bytes] = []
    agent_dir = trial_dir / "agent"
    if not agent_dir.is_dir():
        return None
    for name in _TRAJECTORY_NAMES:
        path = agent_dir / name
        if path.is_file():
            try:
                parts.append(path.read_bytes())
            except OSError:
                continue
    if not parts:
        return None
    digest = hashlib.sha256()
    for blob in sorted(parts, key=len):
        digest.update(blob)
    return digest.hexdigest()


def _read_verifier_reward_both(trial_dir: Path) -> tuple[Any | None, Any | None, str | None, str | None]:
    verifier = trial_dir / "verifier"
    if not verifier.is_dir():
        return None, None, None, None
    txt_raw: Any | None = None
    json_raw: Any | None = None
    txt_path: str | None = None
    json_path: str | None = None
    json_file = verifier / "reward.json"
    if json_file.is_file():
        json_path = str(json_file)
        try:
            json_raw = json.loads(json_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            json_raw = "UNPARSEABLE"
    txt_file = verifier / "reward.txt"
    if txt_file.is_file():
        txt_path = str(txt_file)
        try:
            txt_raw = txt_file.read_text(encoding="utf-8")
        except OSError:
            txt_raw = "UNPARSEABLE"
    return txt_raw, json_raw, txt_path, json_path


def _pick_primary_reward(
    txt_raw: Any | None,
    json_raw: Any | None,
    harbor_reward: float | None,
) -> Any:
    if json_raw is not None:
        return json_raw
    if txt_raw is not None:
        return txt_raw
    return harbor_reward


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


def _load_trajectory_documents(trial_dir: Path, sample: str) -> tuple[list[dict[str, Any]], list[str]]:
    documents: list[dict[str, Any]] = []
    errors: list[str] = []
    agent_dir = trial_dir / "agent"
    if not agent_dir.is_dir():
        return documents, errors
    for name in _TRAJECTORY_NAMES:
        path = agent_dir / name
        if not path.is_file():
            continue
        docs, load_errs = load_atif_for_rl_gate(path)
        errors.extend(load_errs)
        if load_errs:
            continue
        documents.extend(docs)
    return documents, errors


def iter_harbor_records(
    path: Path,
) -> tuple[list[RewardRecord], list[TrajectoryRecord], list[tuple[str, str, str]]]:
    """Return rewards, trajectories, and load errors as (trial_id, path, message)."""
    trials = discover_harbor_trials(path)
    rewards: list[RewardRecord] = []
    trajectories: list[TrajectoryRecord] = []
    load_errors: list[tuple[str, str, str]] = []
    for trial_dir in trials:
        trial_dir = trial_dir.resolve()
        sample = _trial_sample_id(trial_dir)
        result_path = trial_dir / "result.json"
        result: dict[str, Any] = {}
        if result_path.is_file():
            try:
                parsed = json.loads(result_path.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                load_errors.append((sample, str(result_path), f"corrupt result.json: {exc}"))
            else:
                if isinstance(parsed, dict):
                    result = parsed
                else:
                    load_errors.append((sample, str(result_path), "result.json must be a JSON object"))
        prompt = _prompt_id(result, trial_dir)
        harbor_reward, reward_valid = _reward_from_result(result)
        txt_raw, json_raw, txt_path, json_path = _read_verifier_reward_both(trial_dir)
        raw = _pick_primary_reward(txt_raw, json_raw, harbor_reward)
        kind, numeric, keys = reward_kind_and_numeric(raw)
        truncated, timed_out, unsubmitted = _signals_from_logs(trial_dir, result)
        source = str(trial_dir)
        extra: dict[str, Any] = {}
        if txt_path:
            extra["reward_txt_path"] = txt_path
            extra["reward_txt_raw"] = txt_raw
        if json_path:
            extra["reward_json_path"] = json_path
            extra["reward_json_raw"] = json_raw
        if txt_raw is not None and json_raw is not None:
            if not verifier_txt_json_equivalent(txt_raw, json_raw):
                extra["reward_txt_json_mismatch"] = True
        verifier_dir = trial_dir / "verifier"
        if verifier_dir.is_dir() and verifier_dir.is_symlink():
            extra["reward_path_is_directory"] = True
        for reward_path in (verifier_dir / "reward.txt", verifier_dir / "reward.json"):
            if reward_path.exists() and reward_path.is_dir():
                extra["reward_path_is_directory"] = True
        agent_result = result.get("agent_result")
        if isinstance(agent_result, dict) and isinstance(agent_result.get("trace_ok"), bool):
            extra["trace_ok"] = agent_result["trace_ok"]
        verifier_result = result.get("verifier_result")
        if isinstance(verifier_result, dict):
            if verifier_result.get("coerced_reward_zero") is True:
                extra["coerced_reward_zero"] = True
            if verifier_result.get("mask_sample") is True:
                extra["mask_sample"] = True
            if verifier_result.get("dropped") is True:
                extra["dropped"] = True
            if verifier_result.get("verifier_timeout_exclusion") is True:
                extra["verifier_timeout_exclusion"] = True
        log_parts: list[str] = [_read_text(trial_dir / "trial.log")]
        if verifier_dir.is_dir():
            for path in sorted(verifier_dir.glob("*.txt")) + sorted(verifier_dir.glob("*.log")):
                if path.is_file():
                    log_parts.append(_read_text(path))
        combined_log = "\n".join(part for part in log_parts if part)
        if combined_log.strip():
            extra["log_snippet"] = combined_log[:2000]
        rewards.append(
            RewardRecord(
                source=source,
                adapter="harbor",
                prompt_id=prompt,
                sample_id=sample,
                reward_raw=raw,
                reward_numeric=numeric,
                reward_keys=keys,
                reward_kind=kind,
                truncated=truncated,
                timed_out=timed_out,
                unsubmitted=unsubmitted,
                reward_valid=result.get("reward_valid") if isinstance(result.get("reward_valid"), bool) else reward_valid,
                output_hash=_output_hash_from_trial(trial_dir),
                extra=extra,
            )
        )
        docs, traj_errors = _load_trajectory_documents(trial_dir, sample)
        for message in traj_errors:
            load_errors.append((sample, str(trial_dir / "agent"), message))
        for doc in docs:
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
                    path=str(trial_dir / "agent"),
                    payload=doc,
                    tokenizer_eos=str(eos) if eos else None,
                    chat_turn_end=str(turn_end) if turn_end else None,
                    requires_logprobs=bool(meta.get("requires_logprobs") or meta.get("on_policy_logprobs")),
                    trainable_assistant_tokens=int(trainable) if trainable is not None else None,
                    reward_valid=result.get("reward_valid") if isinstance(result.get("reward_valid"), bool) else None,
                )
            )
    return rewards, trajectories, load_errors


def looks_like_harbor(path: Path) -> bool:
    try:
        return bool(discover_harbor_trials(path))
    except ValueError:
        return False