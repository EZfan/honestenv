"""Read-only adapters for trace audit and rl-gate inputs."""

from .jsonl_rollout import (
    JsonlLineDiagnostic,
    JsonlRolloutError,
    iter_jsonl_rollout_records,
    looks_like_jsonl_rollout,
)
from .mini_swe_agent import (
    MiniSWETrajectoryError,
    TrajectoryLoadDiagnostic,
    discover_mini_swe_paths,
    iter_mini_swe_records,
    load_mini_swe_document,
    looks_like_mini_swe_agent,
)
from .types import RewardRecord, TrajectoryRecord

__all__ = [
    "JsonlLineDiagnostic",
    "JsonlRolloutError",
    "MiniSWETrajectoryError",
    "RewardRecord",
    "TrajectoryLoadDiagnostic",
    "TrajectoryRecord",
    "discover_mini_swe_paths",
    "iter_jsonl_rollout_records",
    "iter_mini_swe_records",
    "load_mini_swe_document",
    "looks_like_jsonl_rollout",
    "looks_like_mini_swe_agent",
]