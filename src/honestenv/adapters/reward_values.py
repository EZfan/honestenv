"""Reward parsing, non-finite detection, and canonical comparison tokens."""

from __future__ import annotations

import json
import math
from typing import Any


def contains_invalid_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return True
    if isinstance(value, dict):
        return any(contains_invalid_bool(item) for item in value.values())
    if isinstance(value, list):
        return any(contains_invalid_bool(item) for item in value)
    return False


def contains_non_finite(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, float):
        return not math.isfinite(value)
    if type(value) is int:
        return not math.isfinite(float(value))
    if isinstance(value, str):
        stripped = value.strip().lower()
        if stripped in ("nan", "+inf", "-inf", "inf", "infinity"):
            return True
        try:
            return not math.isfinite(float(stripped))
        except ValueError:
            return False
    if isinstance(value, dict):
        return any(contains_non_finite(item) for item in value.values())
    if isinstance(value, list):
        return any(contains_non_finite(item) for item in value)
    return False


def _normalize_for_canonical(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if type(value) is int:
        return float(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            return {"__non_finite__": str(value)}
        return value
    if isinstance(value, str):
        stripped = value.strip()
        lowered = stripped.lower()
        if lowered in ("nan", "+inf", "-inf", "inf", "infinity"):
            return {"__non_finite__": lowered}
        try:
            numeric = float(stripped)
            if math.isfinite(numeric):
                return numeric
        except ValueError:
            pass
        return stripped
    if isinstance(value, dict):
        return {str(key): _normalize_for_canonical(item) for key, item in sorted(value.items(), key=lambda p: str(p[0]))}
    if isinstance(value, list):
        return [_normalize_for_canonical(item) for item in value]
    return str(value)


def _txt_scalar_float(text: Any) -> float | None:
    if not isinstance(text, str):
        return None
    stripped = text.strip()
    if not stripped:
        return None
    try:
        value = float(stripped)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def verifier_txt_json_equivalent(txt_raw: Any, json_raw: Any) -> bool:
    """True when Harbor reward.txt scalar matches a single-key reward.json score."""
    if txt_raw == "UNPARSEABLE" or json_raw == "UNPARSEABLE":
        return False
    txt_num = _txt_scalar_float(txt_raw)
    if txt_num is None:
        return canonical_reward_token(txt_raw) == canonical_reward_token(json_raw)
    if isinstance(json_raw, (int, float)) and not isinstance(json_raw, bool):
        return float(json_raw) == txt_num
    if isinstance(json_raw, dict) and len(json_raw) == 1:
        key, value = next(iter(json_raw.items()))
        if key in ("reward", "score") and isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value) == txt_num
    return canonical_reward_token(txt_raw) == canonical_reward_token(json_raw)


def canonical_reward_token(raw: Any) -> str:
    """Stable hashable token for strict equality (RL003 / RL005)."""
    if raw == "UNPARSEABLE":
        return "unparseable"
    normalized = _normalize_for_canonical(raw)
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def reward_kind_and_numeric(raw: Any) -> tuple[str, float | None, tuple[str, ...] | None]:
    if raw is None:
        return "none", None, None
    if raw == "UNPARSEABLE":
        return "unparseable", None, None
    if contains_non_finite(raw):
        keys = tuple(sorted(str(k) for k in raw.keys())) if isinstance(raw, dict) else None
        return "non_finite", None, keys
    if contains_invalid_bool(raw):
        keys = tuple(sorted(str(k) for k in raw.keys())) if isinstance(raw, dict) else None
        return "invalid_bool", None, keys
    if isinstance(raw, bool):
        return "invalid_bool", None, None
    if type(raw) is int:
        return "int", float(raw), None
    if type(raw) is float:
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
            _, numeric, _ = reward_kind_and_numeric(raw.get("reward"))
        elif "score" in raw:
            _, numeric, _ = reward_kind_and_numeric(raw.get("score"))
        return "dict", numeric, keys
    if isinstance(raw, list):
        return "list", None, None
    return "other", None, None