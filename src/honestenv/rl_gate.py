"""Deterministic RL pre-training reward and trajectory gate (no LLM)."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from . import __version__
from .adapters.harbor import iter_harbor_records, looks_like_harbor
from .adapters.reward_values import canonical_reward_token, contains_non_finite
from .adapters.inspect_ai import InspectEvalError, discover_inspect_evals, looks_like_inspect, read_inspect_eval
from .adapters.jsonl_rollout import JsonlRolloutError, iter_jsonl_rollout_records, looks_like_jsonl_rollout
from .adapters.mini_swe_agent import MiniSWETrajectoryError, iter_mini_swe_records, looks_like_mini_swe_agent
from .adapters.rewards import iter_rewards_file, looks_like_rewards
from .adapters.swebench import iter_swebench_records, looks_like_swebench
from .adapters.types import RewardRecord, TrajectoryRecord
from .adapters.verifiers import iter_verifiers_records, looks_like_verifiers
from .reward_validity import (
    agent_inducible_exclusion_inflation,
    build_ledger,
    compute_denominator_drift,
    ledger_as_dict,
)
from .train_config import TrainConfig, load_train_config

AdapterName = Literal["auto", "harbor", "inspect", "swebench", "rewards", "mini-swe-agent", "jsonl", "verifiers"]
FormatName = Literal["json", "markdown", "sarif"]

_RULE_PREFIX = "RL"


@dataclass(frozen=True)
class RLFinding:
    rule_id: str
    severity: str
    source: str
    message: str
    evidence: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class RLGateReport:
    path: str
    adapter: str
    findings: list[RLFinding] = field(default_factory=list)
    sample_count: int = 0
    reward_validity_ledger: dict[str, Any] = field(default_factory=dict)
    denominator_drift: dict[str, Any] = field(default_factory=dict)

    def summary(self) -> dict[str, int]:
        errors = sum(1 for f in self.findings if f.severity == "ERROR")
        warnings = sum(1 for f in self.findings if f.severity == "WARNING")
        return {"errors": errors, "warnings": warnings, "total": len(self.findings)}

    def as_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "version": __version__,
            "path": self.path,
            "adapter": self.adapter,
            "sample_count": self.sample_count,
            "summary": self.summary(),
            "findings": [item.as_dict() for item in self.findings],
        }
        if self.reward_validity_ledger:
            payload["reward_validity_ledger"] = self.reward_validity_ledger
        if self.denominator_drift:
            payload["denominator_drift"] = self.denominator_drift
        return payload


class RLGateInputError(ValueError):
    """Invalid or empty rl-gate input (exit code 2)."""


def _finding(
    rule: str,
    *,
    severity: str,
    source: str,
    message: str,
    evidence: str | None = None,
) -> RLFinding:
    if rule.startswith("SWB"):
        rule_id = rule
    elif rule.startswith(_RULE_PREFIX):
        rule_id = rule
    else:
        rule_id = f"{_RULE_PREFIX}{rule}"
    return RLFinding(rule_id=rule_id, severity=severity, source=source, message=message, evidence=evidence)


def _snippet(text: str, limit: int = 400) -> str:
    cleaned = text.strip().replace("\r\n", "\n")
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


def _detect_adapter(path: Path, adapter: AdapterName) -> AdapterName:
    if adapter != "auto":
        return adapter
    if looks_like_inspect(path):
        return "inspect"
    if looks_like_swebench(path):
        return "swebench"
    if looks_like_mini_swe_agent(path):
        return "mini-swe-agent"
    if looks_like_verifiers(path):
        return "verifiers"
    if looks_like_jsonl_rollout(path):
        return "jsonl"
    if looks_like_rewards(path):
        return "rewards"
    if looks_like_harbor(path):
        return "harbor"
    if path.is_file() and path.suffix == ".eval":
        return "inspect"
    raise RLGateInputError(f"could not detect adapter for {path}")


def _load_inputs(
    path: Path,
    adapter: AdapterName,
) -> tuple[list[RewardRecord], list[TrajectoryRecord], str, list[RLFinding]]:
    extra_findings: list[RLFinding] = []
    resolved = _detect_adapter(path, adapter)
    rewards: list[RewardRecord] = []
    trajectories: list[TrajectoryRecord] = []
    if resolved == "harbor":
        rewards, trajectories, harbor_errors = iter_harbor_records(path)
        for _trial_id, file_path, message in harbor_errors:
            extra_findings.append(
                _finding(
                    "CORRUPT",
                    severity="ERROR",
                    source=file_path,
                    message=message,
                )
            )
    elif resolved == "inspect":
        evals = discover_inspect_evals(path)
        if not evals:
            raise RLGateInputError(f"no .eval files under {path}")
        for eval_path in evals:
            try:
                rewards.extend(read_inspect_eval(eval_path))
            except InspectEvalError as exc:
                raise RLGateInputError(str(exc)) from exc
    elif resolved == "swebench":
        try:
            records, hazards = iter_swebench_records(path)
        except ValueError as exc:
            raise RLGateInputError(str(exc)) from exc
        rewards.extend(records)
        for hazard in hazards:
            extra_findings.append(
                _finding(
                    "SWB001",
                    severity="WARNING",
                    source=hazard.source,
                    message=f"[{hazard.instance_id}] {hazard.message}",
                    evidence=hazard.evidence,
                )
            )
    elif resolved == "rewards":
        try:
            rewards = iter_rewards_file(path)
        except ValueError as exc:
            raise RLGateInputError(str(exc)) from exc
    elif resolved == "mini-swe-agent":
        try:
            rewards, trajectories, diagnostics = iter_mini_swe_records(path)
        except MiniSWETrajectoryError as exc:
            raise RLGateInputError(str(exc)) from exc
        for item in diagnostics:
            extra_findings.append(
                _finding(
                    "CORRUPT",
                    severity="ERROR",
                    source=item.path,
                    message=item.message,
                )
            )
    elif resolved == "jsonl":
        try:
            rewards, trajectories, line_errors = iter_jsonl_rollout_records(path)
        except JsonlRolloutError as exc:
            raise RLGateInputError(str(exc)) from exc
        for item in line_errors:
            extra_findings.append(
                _finding(
                    "CORRUPT",
                    severity="ERROR",
                    source=item.path,
                    message=item.message,
                )
            )
    elif resolved == "verifiers":
        try:
            rewards, trajectories, line_errors = iter_verifiers_records(path)
        except JsonlRolloutError as exc:
            raise RLGateInputError(str(exc)) from exc
        for item in line_errors:
            extra_findings.append(
                _finding(
                    "CORRUPT",
                    severity="ERROR",
                    source=item.path,
                    message=item.message,
                )
            )
    else:
        raise RLGateInputError(f"unsupported adapter {resolved}")
    if not rewards and not trajectories:
        raise RLGateInputError(f"no reward samples found for adapter {resolved} at {path}")
    return rewards, trajectories, resolved, extra_findings


def _check_rl001(records: list[RewardRecord]) -> list[RLFinding]:
    findings: list[RLFinding] = []
    for rec in records:
        if rec.reward_kind == "invalid_bool":
            findings.append(
                _finding(
                    "001",
                    severity="ERROR",
                    source=rec.source,
                    message="Boolean reward is not a valid numeric reward",
                    evidence=str(rec.reward_raw),
                )
            )
        elif rec.reward_kind == "non_finite":
            findings.append(
                _finding(
                    "001",
                    severity="ERROR",
                    source=rec.source,
                    message="Non-finite reward (NaN/Inf) or explicit non-finite token",
                    evidence=str(rec.reward_raw),
                )
            )
        elif rec.reward_kind == "unparseable":
            findings.append(
                _finding(
                    "001",
                    severity="ERROR",
                    source=rec.source,
                    message="Unparseable non-numeric reward",
                    evidence=str(rec.reward_raw)[:200],
                )
            )
        elif isinstance(rec.reward_raw, str):
            lowered = rec.reward_raw.strip().lower()
            if lowered in ("nan", "inf", "+inf", "-inf", "infinity"):
                findings.append(
                    _finding(
                        "001",
                        severity="ERROR",
                        source=rec.source,
                        message="Non-finite reward string",
                        evidence=rec.reward_raw,
                    )
                )
    return findings


def _check_rl002(records: list[RewardRecord]) -> list[RLFinding]:
    skip_kinds = frozenset({"non_finite", "unparseable", "invalid_bool", "none"})
    kinds: set[str] = set()
    key_sets: set[tuple[str, ...]] = set()
    findings: list[RLFinding] = []
    for rec in records:
        if rec.extra.get("reward_txt_json_mismatch"):
            findings.append(
                _finding(
                    "002",
                    severity="ERROR",
                    source=rec.source,
                    message="reward.txt and reward.json disagree for the same trial",
                    evidence=(
                        f"txt={rec.extra.get('reward_txt_raw')!r} "
                        f"json={rec.extra.get('reward_json_raw')!r}"
                    ),
                )
            )
        if rec.reward_kind in skip_kinds:
            continue
        kinds.add(rec.reward_kind)
        if rec.reward_keys:
            key_sets.add(rec.reward_keys)
    if len(kinds) > 1:
        findings.append(
            _finding(
                "002",
                severity="ERROR",
                source="aggregate",
                message=f"Inconsistent reward value types across samples: {sorted(kinds)}",
            )
        )
    if len(key_sets) > 1:
        findings.append(
            _finding(
                "002",
                severity="ERROR",
                source="aggregate",
                message="Inconsistent reward dict key sets across samples",
                evidence="; ".join(str(sorted(keys)) for keys in sorted(key_sets)),
            )
        )
    return findings


def _strict_group_values(records: list[RewardRecord]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for rec in records:
        if rec.reward_kind in ("non_finite", "unparseable", "invalid_bool"):
            continue
        groups[rec.prompt_id].append(canonical_reward_token(rec.reward_raw))
    return groups


def _check_rl003(records: list[RewardRecord], *, max_uniform_group_ratio: float, strict: bool) -> list[RLFinding]:
    groups = _strict_group_values(records)
    if not groups:
        return []
    uniform = 0
    for _prompt, values in groups.items():
        if len(values) < 2:
            continue
        if len(set(values)) == 1:
            uniform += 1
    multi = sum(1 for values in groups.values() if len(values) >= 2)
    if multi == 0:
        return []
    ratio = uniform / multi
    if ratio <= max_uniform_group_ratio:
        return []
    severity = "ERROR" if strict else "WARNING"
    return [
        _finding(
            "003",
            severity=severity,
            source="aggregate",
            message=(
                f"Uniform prompt groups ratio {ratio:.3f} exceeds threshold {max_uniform_group_ratio} "
                f"({uniform}/{multi} multi-sample groups strictly identical)"
            ),
        )
    ]


def _check_rl004(records: list[RewardRecord], train: TrainConfig | None) -> list[RLFinding]:
    if train is None:
        return []
    findings: list[RLFinding] = []
    for rec in records:
        if not (rec.truncated or rec.timed_out or rec.unsubmitted):
            continue
        if train.framework == "skyrl":
            if train.train_timeouts is False and (rec.timed_out or rec.truncated):
                findings.append(
                    _finding(
                        "004",
                        severity="ERROR",
                        source=rec.source,
                        message="Timed-out/truncated sample but train_timeouts=false in SkyRL config",
                    )
                )
            if train.require_submission and rec.unsubmitted and rec.reward_numeric not in (None, 0.0):
                findings.append(
                    _finding(
                        "004",
                        severity="ERROR",
                        source=rec.source,
                        message="Missing submission with non-masked reward while require_submission=true",
                    )
                )
        if train.framework == "prime-rl":
            if train.mask_truncated is not True and (rec.truncated or rec.timed_out):
                if rec.reward_numeric is not None:
                    findings.append(
                        _finding(
                            "004",
                            severity="WARNING",
                            source=rec.source,
                            message="Truncated/timed-out trial carries reward but mask_truncated is not enabled",
                        )
                    )
        if train.framework == "verl" and train.response_length is not None:
            if rec.truncated and rec.reward_numeric not in (None, 0.0):
                findings.append(
                    _finding(
                        "004",
                        severity="WARNING",
                        source=rec.source,
                        message="Truncated trajectory with non-zero reward; verify response_length masking",
                        evidence=f"response_length={train.response_length}",
                    )
                )
    return findings


def _check_rl005(records: list[RewardRecord]) -> list[RLFinding]:
    seen: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for rec in records:
        if not rec.output_hash:
            continue
        key = (rec.prompt_id, rec.output_hash)
        seen[key].append((rec.sample_id, canonical_reward_token(rec.reward_raw)))
    findings: list[RLFinding] = []
    for (prompt, ohash), entries in seen.items():
        rewards = {entry[1] for entry in entries}
        if len(rewards) > 1:
            findings.append(
                _finding(
                    "005",
                    severity="ERROR",
                    source=prompt,
                    message="Re-evaluation reward flip for identical prompt/output hash",
                    evidence=f"hash={ohash[:16]}… samples={entries}",
                )
            )
    return findings


_TOOL_ID_RE = re.compile(r"^call_\d+$", re.IGNORECASE)


def _step_logprobs(step: dict[str, Any]) -> Any:
    metrics = step.get("metrics")
    if isinstance(metrics, dict) and metrics.get("logprobs") is not None:
        return metrics.get("logprobs")
    if step.get("logprobs") is not None:
        return step.get("logprobs")
    return step.get("sampling_logprobs")


def _openai_style_call(call: dict[str, Any]) -> bool:
    if isinstance(call.get("function"), dict):
        return True
    if call.get("type") == "function" and isinstance(call.get("function"), dict):
        return True
    return False


def _arguments_field(call: dict[str, Any]) -> Any:
    if isinstance(call.get("function"), dict) and "arguments" in call["function"]:
        return call["function"].get("arguments")
    return call.get("arguments")


def _step_tool_call_lists(step: dict[str, Any]) -> list[list[Any]]:
    found: list[list[Any]] = []
    tool_calls = step.get("tool_calls")
    if isinstance(tool_calls, list):
        found.append(tool_calls)
    message = step.get("message")
    if isinstance(message, dict):
        nested = message.get("tool_calls")
        if isinstance(nested, list):
            found.append(nested)
    return found


def _audit_call_arguments(call: dict[str, Any], traj: TrajectoryRecord, findings: list[RLFinding]) -> None:
    arguments = _arguments_field(call)
    if arguments is None:
        return
    if _openai_style_call(call) or isinstance(call.get("function"), dict):
        if not isinstance(arguments, str):
            findings.append(
                _finding(
                    "006",
                    severity="ERROR",
                    source=traj.path,
                    message="OpenAI-style tool-call arguments must be a JSON string",
                    evidence=str(arguments)[:200],
                )
            )
        elif arguments.strip():
            try:
                json.loads(arguments)
            except json.JSONDecodeError:
                findings.append(
                    _finding(
                        "006",
                        severity="ERROR",
                        source=traj.path,
                        message="OpenAI-style tool-call arguments string is not valid JSON",
                        evidence=arguments[:200],
                    )
                )
    elif isinstance(arguments, str) and arguments.strip():
        try:
            json.loads(arguments)
        except json.JSONDecodeError:
            findings.append(
                _finding(
                    "006",
                    severity="ERROR",
                    source=traj.path,
                    message="Tool-call arguments string is not valid JSON",
                    evidence=arguments[:200],
                )
            )


def _audit_trajectory_rl006(traj: TrajectoryRecord) -> list[RLFinding]:
    findings: list[RLFinding] = []
    payload = traj.payload
    steps = payload.get("steps") if isinstance(payload.get("steps"), list) else []
    seen_ids: dict[str, int] = {}
    for step in steps:
        if not isinstance(step, dict):
            continue
        logprobs = _step_logprobs(step)
        if logprobs is not None and contains_non_finite(logprobs):
            findings.append(
                _finding(
                    "006",
                    severity="ERROR",
                    source=traj.path,
                    message="Non-finite value in sampling logprobs",
                )
            )
        elif traj.requires_logprobs and step.get("source") in ("agent", "assistant"):
            if logprobs is None:
                findings.append(
                    _finding(
                        "006",
                        severity="WARNING",
                        source=traj.path,
                        message="Missing sampling logprobs on assistant step when training requires on-policy logprobs",
                    )
                )
        for tool_calls in _step_tool_call_lists(step):
            for call in tool_calls:
                if not isinstance(call, dict):
                    continue
                call_id = call.get("id") or call.get("tool_call_id")
                if isinstance(call_id, str) and _TOOL_ID_RE.match(call_id):
                    seen_ids[call_id] = seen_ids.get(call_id, 0) + 1
                _audit_call_arguments(call, traj, findings)
    for call_id, count in seen_ids.items():
        if count > 1:
            findings.append(
                _finding(
                    "006",
                    severity="ERROR",
                    source=traj.path,
                    message=f"Colliding generic tool-call id {call_id!r} repeated across steps",
                    evidence=f"count={count}",
                )
            )
    return findings


def _check_rl007(trajectories: list[TrajectoryRecord]) -> list[RLFinding]:
    findings: list[RLFinding] = []
    for traj in trajectories:
        if traj.chat_turn_end and traj.tokenizer_eos and traj.chat_turn_end != traj.tokenizer_eos:
            findings.append(
                _finding(
                    "007",
                    severity="WARNING",
                    source=traj.path,
                    message="Chat template turn-end token differs from tokenizer eos_token without explicit alignment",
                    evidence=f"turn_end={traj.chat_turn_end!r} eos={traj.tokenizer_eos!r}",
                )
            )
    return findings


def _is_atif_v2_schema(schema_version: Any) -> bool:
    text = str(schema_version or "")
    upper = text.upper()
    if upper.startswith("ATIF-V2"):
        return True
    return text.startswith("2")


def _trajectory_ref_ids(payload: dict[str, Any], steps: list[Any]) -> set[str]:
    refs: set[str] = set()
    for step in steps:
        if not isinstance(step, dict):
            continue
        canonical = step.get("canonical")
        if isinstance(canonical, dict):
            subagent = canonical.get("subagent")
            if isinstance(subagent, dict):
                tid = subagent.get("trajectory_id")
                if tid:
                    refs.add(str(tid))
        observation = step.get("observation")
        if isinstance(observation, dict):
            results = observation.get("results")
            if isinstance(results, list):
                for result in results:
                    if not isinstance(result, dict):
                        continue
                    sub_refs = result.get("subagent_trajectory_ref")
                    if isinstance(sub_refs, list):
                        for item in sub_refs:
                            if isinstance(item, dict) and item.get("trajectory_id"):
                                refs.add(str(item["trajectory_id"]))
                    elif isinstance(sub_refs, dict) and sub_refs.get("trajectory_id"):
                        refs.add(str(sub_refs["trajectory_id"]))
        for key in ("subagent_id", "delegate_id", "subtask_id"):
            value = step.get(key)
            if value:
                refs.add(str(value))
        meta = step.get("metadata")
        if isinstance(meta, dict) and meta.get("delegation"):
            refs.add(str(meta["delegation"]))
    return refs


def _present_subagent_trajectory_ids(payload: dict[str, Any], steps: list[Any]) -> set[str]:
    present: set[str] = set()
    known = payload.get("known_trajectory_ids")
    if isinstance(known, list):
        present.update(str(item) for item in known if item)
    subagents = payload.get("subagent_trajectories")
    if isinstance(subagents, dict):
        present.update(str(key) for key in subagents.keys())
    elif isinstance(subagents, list):
        for item in subagents:
            if isinstance(item, dict):
                for key in ("trajectory_id", "id"):
                    if item.get(key):
                        present.add(str(item[key]))
            elif item:
                present.add(str(item))
    for step in steps:
        if not isinstance(step, dict):
            continue
        if step.get("source") == "subagent":
            for key in ("trajectory_id", "subagent_id", "agent_id"):
                if step.get(key):
                    present.add(str(step[key]))
    return present


def _check_rl008(trajectories: list[TrajectoryRecord], records: list[RewardRecord]) -> list[RLFinding]:
    findings: list[RLFinding] = []
    for rec in records:
        if rec.reward_valid is False:
            findings.append(
                _finding(
                    "008",
                    severity="ERROR",
                    source=rec.source,
                    message="Trial marked reward_valid=false; reject for training export",
                )
            )
    for traj in trajectories:
        if traj.reward_valid is False:
            findings.append(
                _finding(
                    "008",
                    severity="ERROR",
                    source=traj.source,
                    message="Trajectory tied to reward_valid=false trial",
                )
            )
        if traj.trainable_assistant_tokens == 0:
            findings.append(
                _finding(
                    "008",
                    severity="ERROR",
                    source=traj.path,
                    message="Trajectory has zero trainable assistant tokens",
                )
            )
        steps = traj.payload.get("steps") if isinstance(traj.payload.get("steps"), list) else []
        referenced = _trajectory_ref_ids(traj.payload, steps)
        present_subagents = _present_subagent_trajectory_ids(traj.payload, steps)
        missing = referenced - present_subagents
        if missing and (
            _is_atif_v2_schema(traj.payload.get("schema_version"))
            or referenced
        ):
            findings.append(
                _finding(
                    "008",
                    severity="ERROR",
                    source=traj.path,
                    message="ATIF v2 references subagent steps missing from exported trace",
                    evidence=f"missing={sorted(missing)}",
                )
            )
    return findings


_DRIFT_WARN_THRESHOLD = 0.05
_DRIFT_ERROR_THRESHOLD = 0.15


def _check_rl009(
    entries: list,
    drift: dict[str, Any],
    *,
    strict: bool,
) -> list[RLFinding]:
    findings: list[RLFinding] = []
    denominator = drift.get("denominator_drift")
    if isinstance(denominator, (int, float)) and math.isfinite(denominator):
        magnitude = abs(float(denominator))
        if magnitude >= _DRIFT_ERROR_THRESHOLD:
            severity = "ERROR"
        elif magnitude >= _DRIFT_WARN_THRESHOLD:
            severity = "WARNING" if not strict else "ERROR"
        else:
            severity = None
        if severity:
            findings.append(
                _finding(
                    "009",
                    severity=severity,
                    source="aggregate",
                    message=(
                        f"Reward mean denominator drift {denominator:.4f} "
                        f"(framework={drift.get('framework_reported_mean')}, "
                        f"full={drift.get('full_denominator_mean')})"
                    ),
                    evidence=json.dumps(drift.get("counts") or {}),
                )
            )
    inflated, stats = agent_inducible_exclusion_inflation(entries)
    from .reward_validity import has_verifier_timeout_exclusion

    if has_verifier_timeout_exclusion(entries):
        severity = "ERROR" if strict else "WARNING"
        findings.append(
            _finding(
                "009",
                severity=severity,
                source="aggregate",
                message=(
                    "Verifier-timeout exclusions are agent-inducible and can inflate pass@k or GRPO means"
                ),
                evidence=json.dumps(
                    [entry.source for entry in entries if "verifier_timeout_exclusion" in entry.causes]
                ),
            )
        )
    if inflated:
        severity = "ERROR" if strict else "WARNING"
        findings.append(
            _finding(
                "009",
                severity=severity,
                source="aggregate",
                message=(
                    "Agent-inducible exclusions inflate the training denominator "
                    f"({stats['agent_inducible']}/{stats['total']} samples, ratio={stats['ratio']:.3f})"
                ),
                evidence=json.dumps(stats),
            )
        )
    return findings


def run_rl_gate(
    path: Path,
    *,
    adapter: AdapterName = "auto",
    train_config: TrainConfig | None = None,
    max_uniform_group_ratio: float = 0.5,
    strict: bool = False,
) -> RLGateReport:
    path = path.resolve()
    if not path.exists():
        raise RLGateInputError(f"path does not exist: {path}")
    rewards, trajectories, resolved, preamble = _load_inputs(path, adapter)
    findings: list[RLFinding] = list(preamble)
    if train_config and train_config.requires_logprobs:
        trajectories = [
            TrajectoryRecord(
                source=t.source,
                adapter=t.adapter,
                trial_id=t.trial_id,
                path=t.path,
                payload=t.payload,
                tokenizer_eos=t.tokenizer_eos,
                chat_turn_end=t.chat_turn_end,
                requires_logprobs=True,
                trainable_assistant_tokens=t.trainable_assistant_tokens,
                reward_valid=t.reward_valid,
            )
            for t in trajectories
        ]
    findings.extend(_check_rl001(rewards))
    findings.extend(_check_rl002(rewards))
    findings.extend(_check_rl003(rewards, max_uniform_group_ratio=max_uniform_group_ratio, strict=strict))
    findings.extend(_check_rl004(rewards, train_config))
    findings.extend(_check_rl005(rewards))
    for traj in trajectories:
        findings.extend(_audit_trajectory_rl006(traj))
    findings.extend(_check_rl007(trajectories))
    findings.extend(_check_rl008(trajectories, rewards))
    ledger_entries, ledger_counts = build_ledger(rewards)
    drift_payload = compute_denominator_drift(ledger_entries, rewards)
    findings.extend(_check_rl009(ledger_entries, drift_payload, strict=strict))
    # dedupe
    deduped: list[RLFinding] = []
    seen: set[tuple] = set()
    for item in sorted(findings, key=lambda f: (f.rule_id, f.source, f.message)):
        key = (item.rule_id, item.source, item.message)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return RLGateReport(
        path=str(path),
        adapter=resolved,
        findings=deduped,
        sample_count=len(rewards),
        reward_validity_ledger=ledger_as_dict(ledger_entries, ledger_counts),
        denominator_drift=drift_payload,
    )


def rl_gate_exit_code(report: RLGateReport, *, strict: bool = False) -> int:
    for finding in report.findings:
        if finding.severity == "ERROR":
            return 1
    if strict:
        for finding in report.findings:
            if finding.severity == "WARNING":
                return 1
    return 0


def _drift_markdown_lines(drift: dict[str, Any]) -> list[str]:
    if not drift:
        return []
    lines = [
        "",
        "## Denominator drift",
        "",
        f"- Framework mean: **{drift.get('framework_reported_mean')}**",
        f"- Full denominator mean: **{drift.get('full_denominator_mean')}**",
        f"- Drift: **{drift.get('denominator_drift')}**",
    ]
    counts = drift.get("counts")
    if isinstance(counts, dict):
        lines.append(f"- Counts: `{counts}`")
    return lines


def render_rl_gate_markdown(report: RLGateReport) -> str:
    summary = report.summary()
    lines = [
        "# honestenv rl-gate",
        "",
        f"- Path: `{report.path}`",
        f"- Adapter: `{report.adapter}`",
        f"- Samples: **{report.sample_count}**",
        f"- Findings: **{summary['total']}** ({summary['errors']} errors, {summary['warnings']} warnings)",
    ]
    if report.reward_validity_ledger:
        counts = report.reward_validity_ledger.get("counts") or {}
        lines.append(f"- Reward validity counts: `{counts}`")
    lines.extend(_drift_markdown_lines(report.denominator_drift))
    lines.extend(
        [
        "",
        "| Severity | Rule | Source | Message |",
        "|---|---|---|---|",
    ]
    )
    for item in report.findings:
        message = item.message.replace("|", "\\|")
        lines.append(f"| {item.severity} | `{item.rule_id}` | `{item.source}` | {message} |")
    if not report.findings:
        lines.append("| | | | No findings |")
    lines.append("")
    return "\n".join(lines)


def render_rl_gate_summary(report: RLGateReport) -> str:
    summary = report.summary()
    lines = [
        f"honestenv rl-gate: {report.path}",
        f"adapter={report.adapter} samples={report.sample_count} "
        f"findings={summary['total']} ({summary['errors']} errors, {summary['warnings']} warnings)",
    ]
    if report.reward_validity_ledger:
        lines.append(f"reward_validity_counts={report.reward_validity_ledger.get('counts')}")
    drift = report.denominator_drift
    if drift:
        lines.append(
            "denominator_drift="
            f"{drift.get('denominator_drift')} "
            f"(framework_mean={drift.get('framework_reported_mean')}, "
            f"full_mean={drift.get('full_denominator_mean')})"
        )
    lines.append("")
    for item in report.findings:
        lines.append(f"[{item.severity}] {item.rule_id} source={item.source}")
        lines.append(f"  {item.message}")
        if item.evidence:
            lines.append(f"  evidence: {_snippet(item.evidence, 280).replace(chr(10), ' | ')}")
    if not report.findings:
        lines.append("No findings.")
    return "\n".join(lines) + "\n"


def build_rl_gate_sarif(report: RLGateReport) -> dict[str, Any]:
    from .reporting.sarif import build_sarif_document

    rows: list[dict[str, Any]] = []
    for item in report.findings:
        rows.append(
            {
                "rule_id": item.rule_id,
                "level": "error" if item.severity == "ERROR" else "warning",
                "message": item.message,
                "task": report.path,
                "case": item.source,
                "file": item.source,
                "line": 1,
                "details": item.evidence,
                "evidence": item.evidence,
            }
        )
    document = build_sarif_document(rows)
    if report.denominator_drift:
        document.setdefault("properties", {})["denominator_drift"] = report.denominator_drift
    if report.reward_validity_ledger:
        document.setdefault("properties", {})["reward_validity_ledger"] = report.reward_validity_ledger
    return document


def parse_and_load_train_config(
    path: Path | None,
    *,
    framework: str = "auto",
) -> TrainConfig | None:
    if path is None:
        return None
    return load_train_config(path, framework=framework)