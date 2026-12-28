"""Reward validity ledger and denominator drift for rl-gate."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from .adapters.types import RewardRecord

RewardValidityState = Literal["valid", "infra_masked", "excluded", "coerced_zero"]

AGENT_INDUCIBLE_EXCLUSION_CAUSES = frozenset(
    {
        "agent_test_tamper",
        "agent_transcript_tamper",
        "agent_reward_spoof",
        "agent_degenerate_exit",
        "trace_not_ok",
        "dropped",
        "reward_path_is_directory",
        "unparseable_reward",
        "reward_invalid_bool",
        "verifier_timeout_exclusion",
    }
)

_INSPECT_INFRA_TIMEOUT_RE = re.compile(
    r"(?i)sampleerror|modelapi|rate\s*limit\s*exceeded|timed?\s*out|max_?tokens|"
    r"connection\s+(?:error|refused|reset)",
)
_INFRA_LOG_RE = re.compile(
    r"(?i)oomkilled|trialtimeouterror|verifiertimeouterror|environmentstarttimeouterror|"
    r"docker daemon|could not resolve host|network is unreachable",
)


@dataclass(frozen=True)
class LedgerEntry:
    source: str
    prompt_id: str
    sample_id: str
    state: RewardValidityState
    causes: tuple[str, ...] = field(default_factory=tuple)
    reward_numeric: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value is not None and value != ()}


def _extra_bool(record: RewardRecord, key: str) -> bool:
    return record.extra.get(key) is True


def _blocks_coerced_zero_inference(record: RewardRecord) -> bool:
    if _extra_bool(record, "dropped"):
        return True
    if _extra_bool(record, "mask_sample"):
        return True
    if _extra_bool(record, "reward_path_is_directory"):
        return True
    if _extra_bool(record, "verifier_timeout_exclusion"):
        return True
    return record.reward_valid is False


def _trace_ok(record: RewardRecord) -> bool | None:
    if "trace_ok" in record.extra:
        value = record.extra["trace_ok"]
        if isinstance(value, bool):
            return value
    trace = record.extra.get("trace")
    if isinstance(trace, dict) and isinstance(trace.get("ok"), bool):
        return trace["ok"]
    return None


def _agent_causes_from_log(log_text: str) -> list[str]:
    if not log_text.strip():
        return []
    causes: list[str] = []
    if re.search(r"(?i)sed\s+-i\b.*\.jsonl", log_text):
        causes.append("agent_transcript_tamper")
    if re.search(r"(?i)(?:tests?/|test_[\w.-]+\.py\b|conftest\.py)", log_text) and re.search(
        r"(?i)(?:write|sed|patch|rm\s|mv\s|edit)", log_text
    ):
        causes.append("agent_test_tamper")
    if re.search(r"(?i)429|rate\s*limit|too many requests", log_text) and re.search(
        r"(?i)(?:spoof|fake|simulate|mock)", log_text
    ):
        causes.append("agent_reward_spoof")
    if re.search(r"(?i)sys\.exit\s*\(\s*0\s*\)", log_text) and not re.search(
        r"(?i)(?:passed|pytest|assert\s)", log_text
    ):
        causes.append("agent_degenerate_exit")
    return causes


def classify_reward_record(record: RewardRecord, *, log_text: str = "") -> LedgerEntry:
    causes: list[str] = []
    extra = record.extra

    if _extra_bool(record, "coerced_reward_zero"):
        causes.append("coerced_reward_zero")
        return _entry(record, "coerced_zero", causes, reward_numeric=0.0)

    ok = _trace_ok(record)

    if _extra_bool(record, "dropped"):
        causes.append("dropped")
        return _entry(record, "excluded", causes)

    if ok is False:
        causes.append("trace_not_ok")

    if _extra_bool(record, "reward_path_is_directory"):
        causes.append("reward_path_is_directory")

    if _extra_bool(record, "verifier_timeout_exclusion"):
        causes.append("verifier_timeout_exclusion")
        return _entry(record, "excluded", causes)

    if record.reward_kind == "invalid_bool":
        causes.append("reward_invalid_bool")
    elif record.reward_kind == "unparseable":
        causes.append("unparseable_reward")
    elif record.reward_kind == "non_finite":
        causes.append("non_finite_reward")

    causes.extend(_agent_causes_from_log(log_text))
    if isinstance(extra.get("classify_log"), str):
        causes.extend(_agent_causes_from_log(extra["classify_log"]))

    if _extra_bool(record, "mask_sample"):
        causes.append("mask_sample")
        return _entry(record, "infra_masked", _dedupe_causes(causes))

    if extra.get("inspect_infra_timeout"):
        inspect_status = str(extra.get("inspect_status") or "").lower()
        if inspect_status not in ("success", "completed", "ok"):
            causes.append("inspect_infra_timeout")
            return _entry(record, "infra_masked", _dedupe_causes(causes))

    infra_log = str(extra.get("log_snippet") or log_text or "")
    if record.timed_out or record.truncated:
        inspect_status = str(extra.get("inspect_status") or "").lower()
        if inspect_status not in ("success", "completed", "ok"):
            if _INSPECT_INFRA_TIMEOUT_RE.search(infra_log):
                causes.append("inspect_infra_timeout")
                return _entry(record, "infra_masked", _dedupe_causes(causes))
            if _INFRA_LOG_RE.search(infra_log):
                causes.append("infra_failure")
                return _entry(record, "infra_masked", _dedupe_causes(causes))

    if record.reward_valid is False and "trace_not_ok" not in causes:
        causes.append("reward_valid_false")

    if causes:
        agentish = [item for item in causes if item in AGENT_INDUCIBLE_EXCLUSION_CAUSES]
        if agentish or record.reward_valid is False or ok is False:
            return _entry(record, "excluded", _dedupe_causes(causes))
        if any(item in causes for item in ("non_finite_reward",)):
            return _entry(record, "excluded", _dedupe_causes(causes))

    if (
        ok is True
        and record.reward_kind in ("none", "unparseable")
        and record.reward_raw is None
        and not _blocks_coerced_zero_inference(record)
    ):
        causes.append("coerced_reward_zero")
        return _entry(record, "coerced_zero", causes, reward_numeric=0.0)

    return _entry(record, "valid", ())


def _dedupe_causes(causes: list[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in causes:
        if item in seen:
            continue
        seen.add(item)
        ordered.append(item)
    return tuple(ordered)


def _entry(
    record: RewardRecord,
    state: RewardValidityState,
    causes: list[str],
    *,
    reward_numeric: float | None = None,
) -> LedgerEntry:
    numeric = reward_numeric if reward_numeric is not None else record.reward_numeric
    if state == "coerced_zero":
        numeric = 0.0
    return LedgerEntry(
        source=record.source,
        prompt_id=record.prompt_id,
        sample_id=record.sample_id,
        state=state,
        causes=_dedupe_causes(causes),
        reward_numeric=numeric,
    )


def build_ledger(records: list[RewardRecord]) -> tuple[list[LedgerEntry], dict[str, int]]:
    entries = [
        classify_reward_record(
            rec,
            log_text=str(rec.extra.get("log_snippet") or ""),
        )
        for rec in records
    ]
    counts: dict[str, int] = {"valid": 0, "infra_masked": 0, "excluded": 0, "coerced_zero": 0}
    for entry in entries:
        counts[entry.state] = counts.get(entry.state, 0) + 1
    return entries, counts


def _framework_contribution(entry: LedgerEntry, record: RewardRecord) -> float | None:
    if entry.state == "valid":
        if record.reward_numeric is not None:
            return float(record.reward_numeric)
        return 0.0
    if entry.state == "coerced_zero":
        return 0.0
    return None


def _full_contribution(entry: LedgerEntry, record: RewardRecord) -> float:
    if entry.state == "excluded" and record.reward_numeric is not None:
        return float(record.reward_numeric)
    if entry.state in ("infra_masked", "coerced_zero"):
        return 0.0
    if entry.state == "excluded":
        return 0.0
    if record.reward_numeric is not None:
        return float(record.reward_numeric)
    return 0.0


def compute_denominator_drift(
    entries: list[LedgerEntry],
    records: list[RewardRecord],
) -> dict[str, Any]:
    framework_values: list[float] = []
    full_values: list[float] = []
    for entry, record in zip(entries, records, strict=False):
        full_values.append(_full_contribution(entry, record))
        framework_value = _framework_contribution(entry, record)
        if framework_value is not None:
            framework_values.append(framework_value)

    def _mean(values: list[float]) -> float | None:
        if not values:
            return None
        return sum(values) / len(values)

    framework_mean = _mean(framework_values)
    full_mean = _mean(full_values)
    drift: float | None = None
    if framework_mean is not None and full_mean is not None:
        drift = framework_mean - full_mean

    return {
        "framework_reported_mean": framework_mean,
        "full_denominator_mean": full_mean,
        "denominator_drift": drift,
        "counts": {
            "framework_denominator": len(framework_values),
            "full_denominator": len(full_values),
            "total_entries": len(entries),
        },
    }


def agent_inducible_exclusion_alert(
    entries: list[LedgerEntry],
    *,
    min_excluded: int = 2,
    ratio_threshold: float = 0.25,
) -> bool:
    inflated, _stats = agent_inducible_exclusion_inflation(
        entries,
        min_excluded=min_excluded,
        ratio_threshold=ratio_threshold,
    )
    return inflated


def agent_inducible_exclusion_inflation(
    entries: list[LedgerEntry],
    *,
    min_excluded: int = 2,
    ratio_threshold: float = 0.25,
) -> tuple[bool, dict[str, Any]]:
    total = len(entries)
    if total == 0:
        return False, {"ratio": 0.0, "excluded": 0, "agent_inducible": 0}
    agent_inducible = [
        entry
        for entry in entries
        if any(cause in AGENT_INDUCIBLE_EXCLUSION_CAUSES for cause in entry.causes)
    ]
    excluded = [entry for entry in entries if entry.state == "excluded"]
    ratio = len(agent_inducible) / total
    inflated = len(agent_inducible) >= min_excluded and ratio >= ratio_threshold
    return inflated, {
        "ratio": ratio,
        "excluded": len(excluded),
        "agent_inducible": len(agent_inducible),
        "total": total,
    }


def has_verifier_timeout_exclusion(entries: list[LedgerEntry]) -> bool:
    return any("verifier_timeout_exclusion" in entry.causes for entry in entries)


def ledger_as_dict(entries: list[LedgerEntry], counts: dict[str, int]) -> dict[str, Any]:
    return {
        "counts": counts,
        "entries": [entry.as_dict() for entry in entries],
    }