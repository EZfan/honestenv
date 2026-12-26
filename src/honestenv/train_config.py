"""Training framework config parsing for rl-gate RL004 checks."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

FrameworkName = Literal["verl", "skyrl", "prime-rl", "unknown"]


@dataclass(frozen=True)
class TrainConfig:
    framework: FrameworkName
    path: str
    response_length: int | None = None
    advantage_estimator: str | None = None
    train_timeouts: bool | None = None
    require_submission: bool | None = None
    mask_truncated: bool | None = None
    requires_logprobs: bool = False
    raw: dict[str, Any] | None = None


def _load_mapping(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except ImportError as exc:
            raise ValueError(
                f"YAML train config at {path} requires PyYAML; install pyyaml or use JSON"
            ) from exc
        data = yaml.safe_load(text)
    else:
        data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"train config must be a mapping: {path}")
    return data


def _walk_find(data: Any, keys: tuple[str, ...]) -> Any:
    if isinstance(data, dict):
        for key in keys:
            if key in data:
                return data[key]
        for value in data.values():
            found = _walk_find(value, keys)
            if found is not None:
                return found
    elif isinstance(data, list):
        for item in data:
            found = _walk_find(item, keys)
            if found is not None:
                return found
    return None


def _detect_framework(data: dict[str, Any]) -> FrameworkName:
    lowered = json.dumps(data).lower()
    if "skyrl" in lowered or "train_timeouts" in lowered:
        return "skyrl"
    if "mask_truncated" in lowered or "prime-rl" in lowered or "prime_rl" in lowered:
        return "prime-rl"
    if "response_length" in lowered or "verl" in lowered or "ppo" in lowered:
        return "verl"
    return "unknown"


def load_train_config(
    path: Path | None,
    *,
    framework: str = "auto",
) -> TrainConfig | None:
    if path is None:
        return None
    path = path.resolve()
    if not path.is_file():
        raise ValueError(f"train config not found: {path}")
    data = _load_mapping(path)
    fw: FrameworkName
    if framework == "auto":
        fw = _detect_framework(data)
    else:
        fw = framework  # type: ignore[assignment]
    response_length = _walk_find(data, ("response_length", "max_response_length"))
    if isinstance(response_length, (int, float)):
        response_length = int(response_length)
    else:
        response_length = None
    advantage = _walk_find(data, ("advantage_estimator", "advantage_estimator_name"))
    if advantage is not None:
        advantage = str(advantage)
    train_timeouts = _walk_find(data, ("train_timeouts",))
    if train_timeouts is not None:
        train_timeouts = bool(train_timeouts)
    require_submission = _walk_find(data, ("require_submission",))
    if require_submission is not None:
        require_submission = bool(require_submission)
    mask_truncated = _walk_find(data, ("mask_truncated",))
    if mask_truncated is not None:
        mask_truncated = bool(mask_truncated)
    requires_logprobs = bool(_walk_find(data, ("require_logprobs", "on_policy_logprobs", "use_logprobs")))
    return TrainConfig(
        framework=fw,
        path=str(path),
        response_length=response_length,
        advantage_estimator=advantage,
        train_timeouts=train_timeouts,
        require_submission=require_submission,
        mask_truncated=mask_truncated,
        requires_logprobs=requires_logprobs,
        raw=data,
    )