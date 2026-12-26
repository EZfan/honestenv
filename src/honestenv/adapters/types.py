"""Shared record types for rl-gate adapters."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class RewardRecord:
    source: str
    adapter: str
    prompt_id: str
    sample_id: str
    reward_raw: Any
    reward_numeric: float | None = None
    reward_keys: tuple[str, ...] | None = None
    reward_kind: str = "unknown"
    truncated: bool = False
    timed_out: bool = False
    unsubmitted: bool = False
    reward_valid: bool | None = None
    output_hash: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TrajectoryRecord:
    source: str
    adapter: str
    trial_id: str | None
    path: str
    payload: dict[str, Any]
    tokenizer_eos: str | None = None
    chat_turn_end: str | None = None
    requires_logprobs: bool = False
    trainable_assistant_tokens: int | None = None
    reward_valid: bool | None = None