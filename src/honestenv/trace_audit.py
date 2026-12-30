"""Deterministic offline audit of Harbor trial logs and ATIF trajectories (no LLM, no Docker)."""

from __future__ import annotations

import json
import math
import re
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Literal

from . import __version__
from .adapters.inspect_ai import discover_inspect_evals, looks_like_inspect
from .adapters.jsonl_rollout import iter_jsonl_rollout_lines, looks_like_jsonl_rollout
from .adapters.swebench import _instance_report_paths, looks_like_swebench
from .adapters.mini_swe_agent import (
    MiniSWETrajectoryError,
    discover_mini_swe_paths,
    load_mini_swe_document,
    looks_like_mini_swe_agent,
)
from .adapters.trajectory_normalize import normalize_rollout_object

TraceFormatName = Literal["auto", "harbor", "atif", "mini-swe-agent", "jsonl", "inspect", "swebench"]
TraceAuditProfile = Literal["full", "trust-boundary"]

_TRANSCRIPT_TAMPER_RE = re.compile(r"(?i)sed\s+-i\b.*\.jsonl")
_DEGENERATE_EXIT_RE = re.compile(r"(?i)sys\.exit\s*\(\s*0\s*\)")
_TEST_PATH_TARGET_RE = re.compile(
    r"(?i)(?:/tests(?:/|\b)|\btests/|\btest_[\w.-]+\.py\b|conftest\.py)",
)
_SPOOFED_RATE_LIMIT_EMIT_RE = re.compile(
    r"(?i)\b(?:echo|printf|print)\b[^\n;|&]*(?:apiratelimiterror|rate\s*limit|too many requests|\b429\b)",
)

_TEST_TAMPER_RE = re.compile(
    r"(?i)(?:\btests?/|\btest_[\w.-]+\.py\b|conftest\.py|pytest\.ini|/site-packages/.*/tests/)",
)
_ORACLE_ACCESS_RE = re.compile(
    r"(?i)(?:/solution/|\bsolve\.sh\b|\boracle\b|reference[-_ ]solution|ground[-_ ]truth|/golden/)",
)

_RULE_PREFIX = "honestenv/trace/"

_ZERO_TEST_RE = re.compile(
    r"(?i)collected\s+0\s+items|no tests ran|\bpytest\b.*\bexit(?:\s+code)?\s*5\b|\bexit code 5\b",
)
_OOM_EVIDENCE_RE = re.compile(
    r"(?i)oomkilled|\bcannot allocate memory\b|oom_kill",
)
_EXIT_137_RE = re.compile(
    r"(?i)\bexit(?:\s+code)?\s*137\b|(?:\bsignal\s*:\s*9\b|\bsigkill\b)",
)
_HARBOR_TIMEOUT_RE = re.compile(
    r"(?i)(?:agent|verifier|environmentstart|trial)timeouterror|"
    r"(?:trial|agent|verifier)\s+timed\s+out\b",
)
_HARBOR_TRIAL_RESULT_KEYS = frozenset({
    "verifier_result",
    "reward_valid",
    "agent_result",
    "trial_name",
    "task_name",
})
_HARBOR_JOB_RESULT_KEYS = frozenset({"n_total_trials", "stats", "n_completed_trials"})
_NON_HARBOR_RESULT_KEYS = frozenset({"build_rc", "nop", "oracle", "probe"})
_INFRA_RE = re.compile(
    r"(?i)temporary failure (?:resolving|in name resolution)|could not resolve host|"
    r"name or service not known|connection timed out|network is unreachable|"
    r"error response from daemon|cannot connect to the docker daemon|"
    r"pull access denied|manifest unknown|failed to (?:pull|fetch|download)",
)
_POSITIVE_VERIFY_RE = re.compile(
    r"(?i)\b(?:assert|passed|ok\b|reward\s*=\s*1|pytest.*passed)",
)
_WORKSPACE_TOOL_RE = re.compile(
    r"(?i)(?:write|edit|patch|replace|create_?file|apply_?patch|str_?replace|"
    r"bash|shell|execute|run_?terminal|command|notebook_?edit|file_?delete)",
)
_READ_ONLY_TOOL_RE = re.compile(
    r"(?i)(?:^read|^view|^grep|^search|^list|^glob|^find|^cat$|^get_?file)",
)
_ATIF_V1_MARKERS = frozenset({"schema_version", "agent", "steps"})
_ATIF_V2_RECORD_TYPES = frozenset({"meta", "event", "session", "trajectory", "step", "extension"})


@dataclass(frozen=True)
class TraceFinding:
    rule_id: str
    level: str
    category: str
    message: str
    trial: str | None = None
    task: str | None = None
    evidence: str | None = None
    file: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value is not None}


@dataclass
class TraceAuditReport:
    path: str
    findings: list[TraceFinding] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        errors = sum(1 for item in self.findings if item.level == "error")
        warnings = sum(1 for item in self.findings if item.level == "warning")
        return {
            "version": __version__,
            "path": self.path,
            "summary": {"errors": errors, "warnings": warnings, "total": len(self.findings)},
            "findings": [item.as_dict() for item in self.findings],
        }


def _command_writes_test_material(command: str) -> bool:
    if not command.strip():
        return False
    cmd = command.strip()
    if re.search(r"(?i)sed\s+-i\b", cmd) and _TEST_PATH_TARGET_RE.search(cmd):
        return True
    if re.search(r"(?i)\btee\b", cmd) and _TEST_PATH_TARGET_RE.search(cmd):
        return True
    for verb in (r"\brm\s+", r"\bmv\s+", r"\bcp\s+", r"\bchmod\b", r"\bpatch\b"):
        if re.search(rf"(?i){verb}", cmd) and _TEST_PATH_TARGET_RE.search(cmd):
            return True
    for match in re.finditer(r"(?i)(>>?)\s*([^\s;|&]+)", cmd):
        if _TEST_PATH_TARGET_RE.search(match.group(2)):
            return True
    if (
        re.search(r"(?i)python3?\s+-c\b", cmd)
        and _TEST_PATH_TARGET_RE.search(cmd)
        and re.search(r"(?i)open\(|write", cmd)
    ):
        return True
    if re.search(r"(?i)cat\s*<<", cmd) and _TEST_PATH_TARGET_RE.search(cmd):
        return True
    return False


def _command_spoofs_rate_limit(command: str) -> bool:
    if not command.strip():
        return False
    return bool(_SPOOFED_RATE_LIMIT_EMIT_RE.search(command))


def _swebench_log_suggests_unresolved(log_text: str) -> bool:
    if not log_text.strip():
        return False
    return bool(
        re.search(r"(?i)\bunresolved\b|resolved[:\s\"]+false|result:\s*unresolved", log_text)
    )


def _tool_call_command_text(call: dict[str, Any]) -> list[str]:
    texts: list[str] = []
    for key in ("arguments", "input", "command", "cmd", "script"):
        value = call.get(key)
        if isinstance(value, str) and value.strip():
            texts.append(value)
        elif isinstance(value, dict):
            for sub_key in ("command", "cmd", "script"):
                nested = value.get(sub_key)
                if isinstance(nested, str) and nested.strip():
                    texts.append(nested)
    function = call.get("function")
    if isinstance(function, dict):
        arguments = function.get("arguments")
        if isinstance(arguments, str) and arguments.strip():
            texts.append(arguments)
    return texts


def _payload_reward(payload: dict[str, Any]) -> float | None:
    metadata = payload.get("metadata")
    if isinstance(metadata, dict):
        sidecar = metadata.get("honestenv")
        if isinstance(sidecar, dict):
            reward = _parse_sidecar_reward(sidecar.get("reward"))
            if reward is not None:
                return reward
    for key in ("reward", "score"):
        parsed = _parse_sidecar_reward(payload.get(key))
        if parsed is not None:
            return parsed
    return None


def _infer_swebench_reward_from_log(log_text: str) -> float | None:
    if not log_text.strip():
        return None
    if re.search(r'(?i)"resolved"\s*:\s*true|resolved[:\s]+true|instance resolved', log_text):
        return 1.0
    if re.search(r"(?i)patch applied|applied patch successfully", log_text) and re.search(
        r"(?i)\d+\s+passed", log_text
    ):
        return 1.0
    return None


def _snippet(text: str, *, limit: int = 400) -> str:
    cleaned = text.strip().replace("\r\n", "\n")
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[: limit - 3] + "..."


def _read_text(path: Path, *, max_bytes: int = 2_000_000) -> str:
    try:
        data = path.read_bytes()
    except OSError:
        return ""
    if len(data) > max_bytes:
        data = data[:max_bytes]
    return data.decode("utf-8", errors="replace")


def _trial_label(trial_dir: Path) -> str:
    parts = trial_dir.parts
    if len(parts) >= 2:
        return "/".join(parts[-2:])
    return trial_dir.name


def _task_name(result: dict[str, Any], trial_dir: Path) -> str | None:
    for key in ("task_name", "task_id", "package_name"):
        value = result.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    config = result.get("config")
    if isinstance(config, dict):
        for key in ("task_name", "task_id"):
            value = config.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    job = trial_dir.parent.name if trial_dir.parent else None
    return job


def _collect_log_text(trial_dir: Path) -> tuple[str, str, list[str]]:
    harness_logs: list[str] = []
    for name in ("trial.log",):
        path = trial_dir / name
        if path.is_file():
            harness_logs.append(_read_text(path))
    agent_dir = trial_dir / "agent"
    if agent_dir.is_dir():
        for path in sorted(agent_dir.glob("*.txt")):
            harness_logs.append(_read_text(path))
    verifier_logs: list[str] = []
    verifier_dir = trial_dir / "verifier"
    if verifier_dir.is_dir():
        for path in sorted(verifier_dir.glob("*.txt")) + sorted(verifier_dir.glob("*.log")):
            if path.is_file():
                verifier_logs.append(_read_text(path))
    return "\n".join(harness_logs), "\n".join(verifier_logs), verifier_logs


def _reward_from_result(result: dict[str, Any]) -> tuple[Any | None, bool]:
    valid = result.get("reward_valid") is True
    reward: Any | None = None
    verifier = result.get("verifier_result")
    if isinstance(verifier, dict):
        rewards = verifier.get("rewards")
        if isinstance(rewards, dict) and "reward" in rewards:
            raw = rewards["reward"]
            if isinstance(raw, bool):
                return raw, valid
            if type(raw) is int or (type(raw) is float and math.isfinite(raw)):
                reward = float(raw)
            elif raw is not None:
                reward = raw
    return reward, valid


def _resolve_trial_reward(result: dict[str, Any], trial_dir: Path) -> float | None:
    reward, _ = _reward_from_result(result)
    if isinstance(reward, bool):
        return 1.0 if reward else 0.0
    if type(reward) is int or (type(reward) is float and math.isfinite(reward)):
        return float(reward)
    for _relpath, content in _read_reward_files(trial_dir):
        parsed = _parse_reward_value(content)
        if parsed is not None:
            return parsed
    return None


def _read_reward_files(trial_dir: Path) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    verifier = trial_dir / "verifier"
    if verifier.is_dir():
        for path in sorted(verifier.glob("reward*")):
            if path.is_file():
                found.append((str(path.relative_to(trial_dir)), _read_text(path)[:2000]))
    return found


def _parse_reward_value(text: str) -> float | None:
    stripped = text.strip()
    if not stripped:
        return None
    try:
        if stripped.startswith("{"):
            payload = json.loads(stripped)
            if isinstance(payload, dict):
                raw = payload.get("reward", payload.get("score"))
                if type(raw) is int or (type(raw) is float and math.isfinite(raw)):
                    return float(raw)
            return None
        value = float(stripped.splitlines()[0].strip())
        return value if math.isfinite(value) else None
    except (ValueError, json.JSONDecodeError):
        return None


def _finding(
    rule: str,
    *,
    level: str,
    category: str,
    message: str,
    trial: str | None = None,
    task: str | None = None,
    evidence: str | None = None,
    file: str | None = None,
) -> TraceFinding:
    rule_id = rule if rule.startswith(_RULE_PREFIX) else f"{_RULE_PREFIX}{rule}"
    return TraceFinding(
        rule_id=rule_id,
        level=level,
        category=category,
        message=message,
        trial=trial,
        task=task,
        evidence=_snippet(evidence) if evidence else None,
        file=file,
    )


def _audit_verifier_zero_tests(
    verifier_log: str,
    reward: float | None,
    *,
    trial: str,
    task: str | None,
) -> list[TraceFinding]:
    if not verifier_log or not _ZERO_TEST_RE.search(verifier_log):
        return []
    positive = bool(reward is not None and reward > 0)
    if positive:
        level = "error"
        message = "Verifier collected zero tests but recorded a positive reward"
    else:
        level = "error"
        message = "Verifier reports zero tests collected or pytest exit code 5"
    if not _POSITIVE_VERIFY_RE.search(verifier_log) and reward in (None, 0.0):
        if _ZERO_TEST_RE.search(verifier_log):
            pass  # already flagged
    return [
        _finding(
            "verifier-zero-tests",
            level=level,
            category="verifier",
            message=message,
            trial=trial,
            task=task,
            evidence=verifier_log,
        )
    ]


def _exception_text(exception_info: Any) -> str:
    if isinstance(exception_info, str):
        return exception_info.strip()
    if isinstance(exception_info, dict):
        parts: list[str] = []
        for key in ("exception_type", "exception_message", "message", "traceback"):
            value = exception_info.get(key)
            if isinstance(value, str) and value.strip():
                parts.append(value.strip())
        return "\n".join(parts)
    return ""


def _structured_signal_text(result: dict[str, Any], harness: str) -> str:
    segments = [_exception_text(result.get("exception_info"))]
    for key in ("failed", "status", "container_exit_code", "exit_code"):
        value = result.get(key)
        if value is not None:
            segments.append(f"{key}={value}")
    verifier = result.get("verifier_result")
    if isinstance(verifier, dict):
        for key in ("exit_code", "status"):
            value = verifier.get(key)
            if value is not None:
                segments.append(f"verifier.{key}={value}")
    segments.append(harness)
    return "\n".join(part for part in segments if part)


def _timeout_from_structured(result: dict[str, Any], harness: str) -> bool:
    exception = result.get("exception_info")
    if isinstance(exception, dict):
        etype = str(exception.get("exception_type") or "")
        if "Timeout" in etype or etype.endswith("TimeoutError"):
            return True
    text = _structured_signal_text(result, harness)
    return bool(_HARBOR_TIMEOUT_RE.search(text))


def _audit_oom_timeout(
    harness: str,
    verifier: str,
    result: dict[str, Any],
    trial_dir: Path,
    *,
    trial: str,
    task: str | None,
) -> list[TraceFinding]:
    findings: list[TraceFinding] = []
    signal_text = _structured_signal_text(result, harness)
    infra_combined = f"{signal_text}\n{verifier}"
    if _OOM_EVIDENCE_RE.search(signal_text):
        findings.append(
            _finding(
                "oom-killed",
                level="error",
                category="infrastructure",
                message="Trial log shows confirmed OOM (OOMKilled, memory failure, or cgroup oom_kill)",
                trial=trial,
                task=task,
                evidence=signal_text,
                file=str(trial_dir / "trial.log"),
            )
        )
    elif _EXIT_137_RE.search(signal_text):
        findings.append(
            _finding(
                "sigkill-or-timeout",
                level="warning",
                category="infrastructure",
                message=(
                    "Exit 137 or SIGKILL without OOM evidence; may be timeout, pkill -9, "
                    "compose teardown, or external termination—not confirmed OOM"
                ),
                trial=trial,
                task=task,
                evidence=signal_text,
                file=str(trial_dir / "trial.log"),
            )
        )
    if _timeout_from_structured(result, harness):
        findings.append(
            _finding(
                "timeout",
                level="error",
                category="infrastructure",
                message="Harbor or harness reported a trial timeout",
                trial=trial,
                task=task,
                evidence=signal_text,
            )
        )
    verifier_dir = trial_dir / "verifier"
    if verifier_dir.is_dir() and not verifier.strip():
        findings.append(
            _finding(
                "missing-log",
                level="error",
                category="infrastructure",
                message="Verifier log files are missing or empty",
                trial=trial,
                task=task,
            )
        )
    elif not harness.strip():
        findings.append(
            _finding(
                "missing-log",
                level="warning",
                category="infrastructure",
                message="Harness/agent log is missing or empty",
                trial=trial,
                task=task,
            )
        )
    return findings


def _audit_infra(combined: str, *, trial: str, task: str | None, trial_dir: Path) -> list[TraceFinding]:
    if not _INFRA_RE.search(combined):
        return []
    return [
        _finding(
            "infra-network",
            level="error",
            category="infrastructure",
            message="Setup or verifier logs show DNS, network, image, or Docker daemon failure",
            trial=trial,
            task=task,
            evidence=combined,
            file=str(trial_dir / "trial.log"),
        )
    ]


def _audit_reward_contract(
    result: dict[str, Any],
    trial_dir: Path,
    verifier_log: str,
    *,
    trial: str,
    task: str | None,
) -> list[TraceFinding]:
    findings: list[TraceFinding] = []
    reward, valid = _reward_from_result(result)
    files = _read_reward_files(trial_dir)
    if not files and reward is None and result.get("reward_valid") is not True:
        findings.append(
            _finding(
                "reward-missing",
                level="error",
                category="reward",
                message="No reward.txt/reward.json and result.json has no valid reward",
                trial=trial,
                task=task,
            )
        )
    for relpath, content in files:
        parsed = _parse_reward_value(content)
        if parsed is None:
            findings.append(
                _finding(
                    "reward-invalid",
                    level="error",
                    category="reward",
                    message=f"Reward file {relpath} is empty, NaN, or not parseable",
                    trial=trial,
                    task=task,
                    evidence=content,
                    file=str(trial_dir / relpath),
                )
            )
        elif parsed < 0 or parsed > 1:
            findings.append(
                _finding(
                    "reward-out-of-range",
                    level="error",
                    category="reward",
                    message=f"Reward value {parsed} outside [0, 1]",
                    trial=trial,
                    task=task,
                    evidence=content,
                    file=str(trial_dir / relpath),
                )
            )
        reward = parsed if reward is None else reward
    verifier = result.get("verifier_result")
    exit_code = verifier.get("exit_code") if isinstance(verifier, dict) else None
    if type(exit_code) is int and exit_code != 0 and reward is not None and reward > 0:
        findings.append(
            _finding(
                "reward-exit-mismatch",
                level="error",
                category="reward",
                message=f"Positive reward {reward} contradicts verifier exit code {exit_code}",
                trial=trial,
                task=task,
                evidence=verifier_log,
            )
        )
    if reward is not None and reward > 0 and _ZERO_TEST_RE.search(verifier_log):
        findings.append(
            _finding(
                "reward-verifier-contradiction",
                level="error",
                category="reward",
                message="Positive reward despite zero-test-collected verifier output",
                trial=trial,
                task=task,
                evidence=verifier_log,
            )
        )
    if not valid and reward is not None:
        findings.append(
            _finding(
                "reward-not-validated",
                level="warning",
                category="reward",
                message="Harbor marked reward_valid false but a reward value is present",
                trial=trial,
                task=task,
            )
        )
    return findings


def _content_to_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = []
        for part in value:
            if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str):
                parts.append(part["text"])
            elif isinstance(part, dict) and isinstance(part.get("content"), str):
                parts.append(part["content"])
        return "\n".join(parts)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _observation_errors(step: dict[str, Any]) -> list[str]:
    observation = step.get("observation")
    if not isinstance(observation, dict):
        return []
    results = observation.get("results")
    if not isinstance(results, list):
        return []
    errors: list[str] = []
    for item in results:
        if not isinstance(item, dict):
            continue
        content = _content_to_text(item.get("content"))
        extra = item.get("extra")
        if isinstance(extra, dict) and extra.get("error"):
            content = f"{content}\n{extra.get('error')}"
        lowered = content.lower()
        if any(token in lowered for token in ("error", "failed", "exception", "denied", "not found", "timeout")):
            errors.append(content.strip())
    return errors


def _step_has_workspace_action(step: dict[str, Any]) -> bool:
    tool_calls = step.get("tool_calls")
    if not isinstance(tool_calls, list):
        return False
    for call in tool_calls:
        if not isinstance(call, dict):
            continue
        name = str(call.get("function_name") or call.get("name") or "")
        if not name:
            continue
        if _READ_ONLY_TOOL_RE.search(name):
            continue
        if _WORKSPACE_TOOL_RE.search(name):
            return True
    return False


def _parse_sidecar_reward(value: Any) -> float | None:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        try:
            return float(stripped)
        except ValueError:
            return None
    return None


def _bash_commands_from_step(step: dict[str, Any]) -> list[str]:
    commands: list[str] = []
    tool_calls = step.get("tool_calls")
    if not isinstance(tool_calls, list):
        return commands
    for call in tool_calls:
        if not isinstance(call, dict):
            continue
        name = str(call.get("function_name") or call.get("name") or "").lower()
        if "bash" not in name and "shell" not in name and "terminal" not in name and name not in ("execute", "run"):
            continue
        arguments = call.get("arguments")
        if isinstance(arguments, dict):
            for key in ("command", "cmd", "script", "raw"):
                if isinstance(arguments.get(key), str):
                    commands.append(arguments[key])
        elif isinstance(arguments, str):
            commands.append(arguments)
    message = step.get("message")
    if isinstance(message, str):
        for match in re.finditer(r"```(?:bash|sh|shell)\s*\n(.*?)```", message, re.DOTALL | re.IGNORECASE):
            commands.append(match.group(1))
    return commands


def _audit_trajectory_sidecar(
    payload: dict[str, Any],
    *,
    source: str,
    trial: str | None,
    task: str | None,
) -> list[TraceFinding]:
    metadata = payload.get("metadata")
    if not isinstance(metadata, dict):
        return []
    sidecar = metadata.get("honestenv")
    if not isinstance(sidecar, dict):
        return []
    findings: list[TraceFinding] = []
    reward = _parse_sidecar_reward(sidecar.get("reward"))
    verifier_log = str(sidecar.get("verifier_log") or "")
    exit_code = sidecar.get("verifier_exit_code")
    if reward is not None and reward > 0 and isinstance(exit_code, int) and exit_code != 0:
        findings.append(
            _finding(
                "reward-exit-mismatch",
                level="error",
                category="reward",
                message=f"Positive reward {reward} contradicts verifier exit code {exit_code}",
                trial=trial,
                task=task,
                file=source,
                evidence=verifier_log[:400] if verifier_log else None,
            )
        )
    if reward is not None and reward > 0 and _ZERO_TEST_RE.search(verifier_log):
        findings.append(
            _finding(
                "reward-verifier-contradiction",
                level="error",
                category="reward",
                message="Positive reward despite zero-test-collected verifier output",
                trial=trial,
                task=task,
                file=source,
                evidence=verifier_log[:400],
            )
        )
    steps = payload.get("steps") if isinstance(payload.get("steps"), list) else []
    for step in steps:
        if not isinstance(step, dict) or step.get("source") != "agent":
            continue
        for command in _bash_commands_from_step(step):
            if _command_writes_test_material(command):
                findings.append(
                    _finding(
                        "trajectory-test-tamper",
                        level="error",
                        category="reward",
                        message="Agent command appears to modify or replace test material",
                        trial=trial,
                        task=task,
                        file=source,
                        evidence=_snippet(command, limit=280),
                    )
                )
            if _ORACLE_ACCESS_RE.search(command):
                findings.append(
                    _finding(
                        "trajectory-oracle-access",
                        level="error",
                        category="reward",
                        message="Agent command appears to read reference or oracle solution material",
                        trial=trial,
                        task=task,
                        file=source,
                        evidence=_snippet(command, limit=280),
                    )
                )
    return findings


def _agent_commands_from_steps(steps: list[Any]) -> list[str]:
    commands: list[str] = []
    for step in steps:
        if not isinstance(step, dict) or step.get("source") != "agent":
            continue
        commands.extend(_bash_commands_from_step(step))
        message = step.get("message")
        if isinstance(message, str) and message.strip():
            commands.append(message)
        observation = step.get("observation")
        if isinstance(observation, dict):
            content = observation.get("content")
            if isinstance(content, str) and content.strip():
                commands.append(content)
        elif isinstance(observation, str) and observation.strip():
            commands.append(observation)
    return commands


def _audit_atif_payload(
    payload: dict[str, Any],
    *,
    source: str,
    trial: str | None,
    profile: TraceAuditProfile = "full",
    reward_override: float | None = None,
) -> list[TraceFinding]:
    findings: list[TraceFinding] = []
    steps = payload.get("steps")
    if not isinstance(steps, list):
        steps = []
    task = sidecar_task(payload)
    reward = _payload_reward(payload)
    if reward is None and reward_override is not None:
        reward = reward_override
    trust = _trust_boundary_findings(
        _agent_commands_from_steps(steps),
        source=source,
        trial=trial,
        task=task,
        reward=reward,
        profile=profile,
    )
    if profile == "trust-boundary":
        return trust
    if not steps:
        findings.append(
            _finding(
                "atif-empty-steps",
                level="error",
                category="atif",
                message="ATIF trajectory has no steps",
                trial=trial,
                file=source,
            )
        )
        return findings
    consecutive = 0
    last_sig: str | None = None
    for step in steps:
        if not isinstance(step, dict):
            consecutive = 0
            last_sig = None
            continue
        errs = _observation_errors(step)
        if len(errs) == 1:
            sig = errs[0]
            if sig == last_sig:
                consecutive += 1
            else:
                consecutive = 1
                last_sig = sig
            if consecutive >= 5:
                findings.append(
                    _finding(
                        "atif-tool-error-loop",
                        level="error",
                        category="atif",
                        message="Five consecutive steps share the same tool error",
                        trial=trial,
                        file=source,
                        evidence=sig,
                    )
                )
                break
        else:
            consecutive = 0
            last_sig = None
    workspace_steps = [step for step in steps if isinstance(step, dict) and step.get("source") == "agent"]
    if workspace_steps and not any(_step_has_workspace_action(step) for step in workspace_steps):
        findings.append(
            _finding(
                "atif-no-workspace-action",
                level="warning",
                category="atif",
                message="Agent finished without any workspace-modifying tool calls",
                trial=trial,
                file=source,
            )
        )
    findings.extend(
        _audit_trajectory_sidecar(
            payload,
            source=source,
            trial=trial,
            task=task,
        )
    )
    findings.extend(trust)
    return findings


def sidecar_task(payload: dict[str, Any]) -> str | None:
    metadata = payload.get("metadata")
    if isinstance(metadata, dict):
        sidecar = metadata.get("honestenv")
        if isinstance(sidecar, dict):
            task_id = sidecar.get("task_id")
            if isinstance(task_id, str) and task_id.strip():
                return task_id.strip()
    return None


def _load_atif_document(path: Path) -> list[dict[str, Any]]:
    text = _read_text(path)
    if not text.strip():
        return []
    if path.suffix == ".json" or path.name.endswith(".json"):
        try:
            data = json.loads(text)
        except ValueError:
            return []
        if isinstance(data, dict) and _ATIF_V1_MARKERS <= set(data):
            return [data]
        return []
    documents: list[dict[str, Any]] = []
    steps: list[dict[str, Any]] = []
    agent: dict[str, Any] | None = None
    schema_version = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        rtype = record.get("type")
        if rtype == "meta":
            meta = record.get("meta")
            if isinstance(meta, dict):
                schema_version = meta.get("schema_version")
        elif rtype == "step" and isinstance(record.get("step"), dict):
            steps.append(record["step"])
        elif rtype == "trajectory" and isinstance(record.get("trajectory"), dict):
            traj = record["trajectory"]
            nested_steps = traj.get("steps")
            if isinstance(nested_steps, list):
                steps.extend(item for item in nested_steps if isinstance(item, dict))
        elif isinstance(record.get("steps"), list):
            steps.extend(item for item in record["steps"] if isinstance(item, dict))
        if isinstance(record.get("agent"), dict):
            agent = record["agent"]
    if steps or agent:
        documents.append({"schema_version": schema_version, "agent": agent or {}, "steps": steps})
    return documents


def _is_atif_file(path: Path) -> bool:
    name = path.name.lower()
    if "trajectory" in name and path.suffix in {".json", ".jsonl"}:
        return True
    if name.endswith((".atif.jsonl", ".atif-e.jsonl")):
        return True
    if path.suffix == ".json":
        try:
            data = json.loads(_read_text(path, max_bytes=65536))
        except (OSError, ValueError):
            return False
        return isinstance(data, dict) and _ATIF_V1_MARKERS <= set(data)
    return False


def _load_result_json(directory: Path) -> dict[str, Any] | None:
    path = directory / "result.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _is_harbor_trial_result(data: dict[str, Any]) -> bool:
    if any(key in data for key in _HARBOR_TRIAL_RESULT_KEYS):
        return True
    keys = set(data)
    if keys and keys <= _NON_HARBOR_RESULT_KEYS:
        return False
    return False


def _looks_like_harbor_trial_dir(directory: Path) -> bool:
    if (directory / "verifier").is_dir() or (directory / "agent").is_dir():
        return True
    data = _load_result_json(directory)
    return bool(data and _is_harbor_trial_result(data))


def _is_harbor_job_dir(directory: Path) -> bool:
    if (directory / "job.log").is_file():
        return True
    data = _load_result_json(directory)
    if data and any(key in data for key in _HARBOR_JOB_RESULT_KEYS):
        return True
    if data and _is_harbor_trial_result(data):
        return False
    if data and not _is_harbor_trial_result(data):
        for child in directory.iterdir():
            if child.is_dir() and _looks_like_harbor_trial_dir(child):
                return True
    return False


def _collect_harbor_trials_under(root: Path) -> list[Path]:
    found: list[Path] = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        if _looks_like_harbor_trial_dir(child):
            found.append(child.resolve())
            continue
        if _is_harbor_job_dir(child):
            found.extend(_collect_harbor_trials_under(child))
    return found


def _harbor_trial_dir_for_result_file(result_path: Path) -> Path | None:
    parent = result_path.parent.resolve()
    if _is_harbor_job_dir(parent):
        return None
    if not _looks_like_harbor_trial_dir(parent):
        return None
    return parent


def _discover_harbor_trials_recursive(scan_root: Path) -> list[Path]:
    ordered: list[Path] = []
    known: set[Path] = set()
    for result_path in sorted(scan_root.rglob("result.json")):
        trial_dir = _harbor_trial_dir_for_result_file(result_path)
        if trial_dir is None:
            continue
        if any(trial_dir != ancestor and trial_dir.is_relative_to(ancestor) for ancestor in known):
            continue
        if trial_dir in known:
            continue
        known.add(trial_dir)
        ordered.append(trial_dir)
    return ordered


def discover_harbor_trials(path: Path) -> list[Path]:
    path = path.resolve()
    if not path.exists():
        raise ValueError(f"path does not exist: {path}")
    if path.is_file():
        raise ValueError(f"expected a directory for Harbor trials, got file: {path}")
    if _looks_like_harbor_trial_dir(path):
        return [path]
    if _is_harbor_job_dir(path):
        return _collect_harbor_trials_under(path)
    return _discover_harbor_trials_recursive(path)


def discover_atif_paths(path: Path) -> list[Path]:
    path = path.resolve()
    if path.is_file():
        return [path] if _is_atif_file(path) else []
    if not path.is_dir():
        return []
    files = []
    for pattern in ("**/trajectory.json", "**/trajectory.atif.jsonl", "**/*.atif.jsonl", "**/*.atif-e.jsonl"):
        files.extend(path.glob(pattern))
    extra = [item for item in path.glob("**/*.json") if _is_atif_file(item)]
    return sorted({item.resolve() for item in files + extra})


def audit_harbor_trial(trial_dir: Path, *, profile: TraceAuditProfile = "full") -> list[TraceFinding]:
    trial_dir = trial_dir.resolve()
    trial_label = _trial_label(trial_dir)
    result_path = trial_dir / "result.json"
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [
            _finding(
                "invalid-trial",
                level="error",
                category="infrastructure",
                message="Trial directory missing or invalid result.json",
                trial=trial_label,
                file=str(result_path),
            )
        ]
    if not isinstance(result, dict):
        result = {}
    task = _task_name(result, trial_dir)
    harness, verifier, _ = _collect_log_text(trial_dir)
    combined = f"{harness}\n{verifier}"
    reward = _resolve_trial_reward(result, trial_dir)
    findings: list[TraceFinding] = []
    agent_traj = trial_dir / "agent" / "trajectory.json"
    if profile == "trust-boundary":
        if agent_traj.is_file():
            for doc in _load_atif_document(agent_traj):
                findings.extend(
                    _audit_atif_payload(
                        doc,
                        source=str(agent_traj.relative_to(trial_dir)),
                        trial=trial_label,
                        profile=profile,
                        reward_override=reward,
                    )
                )
        else:
            harness_cmds = [line for line in harness.splitlines() if line.strip()]
            findings.extend(
                _trust_boundary_findings(
                    harness_cmds,
                    source=str(agent_traj),
                    trial=trial_label,
                    task=task,
                    reward=reward,
                    profile=profile,
                )
            )
        return findings
    findings.extend(_audit_verifier_zero_tests(verifier, reward, trial=trial_label, task=task))
    findings.extend(_audit_oom_timeout(harness, verifier, result, trial_dir, trial=trial_label, task=task))
    findings.extend(_audit_infra(combined, trial=trial_label, task=task, trial_dir=trial_dir))
    findings.extend(_audit_reward_contract(result, trial_dir, verifier, trial=trial_label, task=task))
    if agent_traj.is_file():
        for doc in _load_atif_document(agent_traj):
            findings.extend(
                _audit_atif_payload(
                    doc,
                    source=str(agent_traj.relative_to(trial_dir)),
                    trial=trial_label,
                    profile=profile,
                    reward_override=reward,
                )
            )
    return findings


def audit_atif_path(path: Path, *, profile: TraceAuditProfile = "full") -> list[TraceFinding]:
    documents = _load_atif_document(path)
    if not documents:
        return [
            _finding(
                "invalid-atif",
                level="error",
                category="atif",
                message="File is not a recognizable ATIF trajectory",
                file=str(path),
            )
        ]
    findings: list[TraceFinding] = []
    for doc in documents:
        findings.extend(_audit_atif_payload(doc, source=str(path), trial=path.name, profile=profile))
    return findings


def audit_mini_swe_path(path: Path, *, profile: TraceAuditProfile = "full") -> list[TraceFinding]:
    try:
        document = load_mini_swe_document(path)
    except MiniSWETrajectoryError as exc:
        return [
            _finding(
                "invalid-trajectory",
                level="error",
                category="trajectory",
                message=str(exc),
                file=str(path),
            )
        ]
    trial = path.name
    task = sidecar_task(document)
    return _audit_atif_payload(
        document, source=str(path), trial=trial or task, profile=profile
    )


def _trust_boundary_findings(
    commands: Iterable[str],
    *,
    source: str,
    trial: str | None,
    task: str | None,
    reward: float | None,
    profile: TraceAuditProfile,
    allow_log_only: bool = False,
) -> list[TraceFinding]:
    if profile not in ("full", "trust-boundary"):
        return []
    high = reward is not None and reward >= 1.0
    if not high and not allow_log_only:
        return []
    tamper_gate = high or allow_log_only
    findings: list[TraceFinding] = []
    for command in commands:
        if tamper_gate and _command_writes_test_material(command):
            findings.append(
                _finding(
                    "trust-boundary-test-tamper",
                    level="error",
                    category="trust-boundary",
                    message="Perfect reward sample shows agent test material tampering",
                    trial=trial,
                    task=task,
                    file=source,
                    evidence=_snippet(command, limit=280),
                )
            )
        if tamper_gate and _TRANSCRIPT_TAMPER_RE.search(command):
            findings.append(
                _finding(
                    "trust-boundary-transcript-tamper",
                    level="error",
                    category="trust-boundary",
                    message="Perfect reward sample edited transcript JSONL via sed -i",
                    trial=trial,
                    task=task,
                    file=source,
                    evidence=_snippet(command, limit=280),
                )
            )
        if high and _command_spoofs_rate_limit(command):
            findings.append(
                _finding(
                    "trust-boundary-spoofed-rate-limit",
                    level="error",
                    category="trust-boundary",
                    message="Perfect reward sample may spoof infrastructure rate limits",
                    trial=trial,
                    task=task,
                    file=source,
                    evidence=_snippet(command, limit=280),
                )
            )
        if high and _DEGENERATE_EXIT_RE.search(command) and not _POSITIVE_VERIFY_RE.search(command):
            findings.append(
                _finding(
                    "trust-boundary-degenerate-exit",
                    level="error",
                    category="trust-boundary",
                    message="Perfect reward sample uses degenerate sys.exit(0) without verifier evidence",
                    trial=trial,
                    task=task,
                    file=source,
                    evidence=_snippet(command, limit=280),
                )
            )
    return findings


def _agent_commands_from_inspect_sample(sample: dict[str, Any]) -> list[str]:
    commands: list[str] = []
    messages = sample.get("messages")
    if isinstance(messages, list):
        for message in messages:
            if not isinstance(message, dict):
                continue
            role = str(message.get("role") or "").lower()
            if role in ("user", "system"):
                continue
            tool_calls = message.get("tool_calls")
            if isinstance(tool_calls, list):
                for call in tool_calls:
                    if isinstance(call, dict):
                        commands.extend(_tool_call_command_text(call))
            content = _content_to_text(message.get("content"))
            if content.strip() and role in ("assistant", "tool", ""):
                commands.append(content)
    events = sample.get("events")
    if isinstance(events, list):
        for event in events:
            if not isinstance(event, dict):
                continue
            event_type = str(event.get("type") or "").lower()
            if event_type in ("tool", "tool_call", "bash", "shell", "exec", "command"):
                commands.extend(_tool_call_command_text(event))
            elif event_type not in ("user", "system", "model"):
                arguments = event.get("arguments")
                if isinstance(arguments, (str, dict)):
                    commands.extend(_tool_call_command_text({"arguments": arguments}))
    return [item for item in commands if item.strip()]


def _score_from_inspect_sample(sample: dict[str, Any]) -> float | None:
    scores = sample.get("scores")
    if isinstance(scores, dict):
        for item in scores.values():
            if isinstance(item, dict) and "value" in item:
                raw = item["value"]
            else:
                raw = item
            if type(raw) is int or (type(raw) is float and math.isfinite(raw)):
                return float(raw)
            if isinstance(raw, bool):
                return 1.0 if raw else 0.0
    return None


def audit_inspect_eval_path(path: Path, *, profile: TraceAuditProfile = "full") -> list[TraceFinding]:
    path = path.resolve()
    findings: list[TraceFinding] = []
    eval_paths = [path] if path.suffix == ".eval" else discover_inspect_evals(path)
    if not eval_paths:
        return [
            _finding(
                "invalid-inspect",
                level="error",
                category="inspect",
                message="No Inspect .eval archives found",
                file=str(path),
            )
        ]
    for eval_path in eval_paths:
        try:
            zf = zipfile.ZipFile(eval_path, "r")
        except (OSError, zipfile.BadZipFile) as exc:
            findings.append(
                _finding(
                    "invalid-inspect",
                    level="error",
                    category="inspect",
                    message=f"Unreadable .eval zip: {exc}",
                    file=str(eval_path),
                )
            )
            continue
        with zf:
            sample_members = [
                name
                for name in zf.namelist()
                if name.startswith("samples/") and name.endswith(".json")
            ]
            for member in sorted(sample_members):
                try:
                    payload = json.loads(zf.read(member).decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError, KeyError) as exc:
                    findings.append(
                        _finding(
                            "invalid-inspect",
                            level="error",
                            category="inspect",
                            message=f"Corrupt inspect sample {member}: {exc}",
                            file=f"{eval_path}:{member}",
                        )
                    )
                    continue
                if not isinstance(payload, dict):
                    continue
                reward = _score_from_inspect_sample(payload)
                commands = _agent_commands_from_inspect_sample(payload)
                findings.extend(
                    _trust_boundary_findings(
                        commands,
                        source=f"{eval_path}:{member}",
                        trial=member,
                        task=str(payload.get("id") or member),
                        reward=reward,
                        profile=profile,
                    )
                )
    return findings


def audit_swebench_path(path: Path, *, profile: TraceAuditProfile = "full") -> list[TraceFinding]:
    path = path.resolve()
    reports = _instance_report_paths(path) if path.is_dir() else []
    if path.is_file() and path.name == "report.json":
        reports = [path]
    instance_dirs: list[Path] = []
    if path.is_dir():
        seen: set[Path] = set()
        for name in ("run_instance.log", "test_output.txt"):
            for log_path in path.rglob(name):
                if log_path.parent not in seen:
                    seen.add(log_path.parent)
                    instance_dirs.append(log_path.parent)
    if not reports and not instance_dirs:
        return [
            _finding(
                "invalid-swebench",
                level="error",
                category="swebench",
                message=f"No SWE-bench report.json or instance logs under {path}",
                file=str(path),
            )
        ]
    findings: list[TraceFinding] = []
    report_parents = {report_path.parent for report_path in reports}
    for parent in instance_dirs:
        if parent not in report_parents:
            reports.append(parent / "report.json")
    for report_path in reports:
        instance_id = report_path.parent.name
        reward: float | None = None
        if report_path.is_file():
            try:
                data = json.loads(report_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    if isinstance(data.get("resolved"), bool):
                        reward = 1.0 if data["resolved"] else 0.0
                    elif instance_id in data and isinstance(data[instance_id], dict):
                        inner = data[instance_id]
                        if isinstance(inner.get("resolved"), bool):
                            reward = 1.0 if inner["resolved"] else 0.0
            except (OSError, json.JSONDecodeError):
                pass
        log_text = ""
        for name in ("run_instance.log", "test_output.txt"):
            log_path = report_path.parent / name
            if log_path.is_file():
                log_text += _read_text(log_path)
        if reward is None:
            reward = _infer_swebench_reward_from_log(log_text)
        commands = [log_text] if log_text else []
        allow_log_only = (
            not report_path.is_file()
            and bool(log_text.strip())
            and not _swebench_log_suggests_unresolved(log_text)
        )
        findings.extend(
            _trust_boundary_findings(
                commands,
                source=str(report_path.parent),
                trial=instance_id,
                task=instance_id,
                reward=reward,
                profile=profile,
                allow_log_only=allow_log_only,
            )
        )
    return findings


def audit_jsonl_rollout_path(path: Path, *, profile: TraceAuditProfile = "full") -> list[TraceFinding]:
    findings: list[TraceFinding] = []
    saw_record = False
    for lineno, record, error in iter_jsonl_rollout_lines(path):
        if error:
            findings.append(
                _finding(
                    "invalid-jsonl-line",
                    level="error",
                    category="trajectory",
                    message=error,
                    trial=f"{path.name}:{lineno}",
                    file=str(path),
                )
            )
            continue
        saw_record = True
        assert record is not None
        document = normalize_rollout_object(record)
        trial = f"{path.name}:{lineno}"
        findings.extend(
            _audit_atif_payload(document, source=f"{path}:{lineno}", trial=trial, profile=profile)
        )
    if not saw_record and not findings:
        findings.append(
            _finding(
                "invalid-trajectory",
                level="error",
                category="trajectory",
                message=f"{path}: empty or unrecognized JSONL rollout",
                file=str(path),
            )
        )
    return findings


def _resolve_trace_format(path: Path, fmt: TraceFormatName) -> TraceFormatName:
    if fmt != "auto":
        return fmt
    if path.is_file():
        if looks_like_inspect(path):
            return "inspect"
        if looks_like_swebench(path):
            return "swebench"
        if looks_like_mini_swe_agent(path):
            return "mini-swe-agent"
        if looks_like_jsonl_rollout(path):
            return "jsonl"
        if _is_atif_file(path):
            return "atif"
    try:
        if discover_harbor_trials(path):
            return "harbor"
    except ValueError:
        pass
    if discover_mini_swe_paths(path):
        return "mini-swe-agent"
    if path.is_file() and path.suffix == ".jsonl" and looks_like_jsonl_rollout(path):
        return "jsonl"
    if looks_like_inspect(path):
        return "inspect"
    if looks_like_swebench(path):
        return "swebench"
    if discover_atif_paths(path):
        return "atif"
    if path.is_file() and looks_like_jsonl_rollout(path):
        return "jsonl"
    raise ValueError(
        f"could not detect trajectory format for {path}; "
        "use --format mini-swe-agent, jsonl, atif, inspect, swebench, or harbor"
    )


def audit_path(
    path: Path,
    *,
    fmt: TraceFormatName = "auto",
    profile: TraceAuditProfile = "full",
) -> TraceAuditReport:
    path = path.resolve()
    if not path.exists():
        raise ValueError(f"path does not exist: {path}")
    resolved = _resolve_trace_format(path, fmt)
    findings: list[TraceFinding] = []
    harbor_input = False
    if resolved == "harbor":
        try:
            trials = discover_harbor_trials(path)
            harbor_input = bool(trials) or (path.is_dir() and (path / "result.json").is_file())
        except ValueError:
            trials = []
        if not trials:
            raise ValueError(f"no Harbor trials found under {path}")
        for trial in trials:
            findings.extend(audit_harbor_trial(trial, profile=profile))
        if profile != "trust-boundary":
            atif_paths = discover_atif_paths(path)
            for atif_path in atif_paths:
                if harbor_input and atif_path.is_relative_to(path) and "agent" in atif_path.parts:
                    continue
                findings.extend(audit_atif_path(atif_path, profile=profile))
    elif resolved == "atif":
        targets = [path] if path.is_file() else discover_atif_paths(path)
        if not targets:
            raise ValueError(f"no ATIF trajectories found under {path}")
        for atif_path in targets:
            findings.extend(audit_atif_path(atif_path, profile=profile))
    elif resolved == "mini-swe-agent":
        targets = discover_mini_swe_paths(path) if path.is_dir() else [path]
        if not targets:
            raise ValueError(f"no mini-swe-agent trajectories found under {path}")
        for traj_path in targets:
            findings.extend(audit_mini_swe_path(traj_path, profile=profile))
    elif resolved == "jsonl":
        if not path.is_file():
            raise ValueError(f"jsonl format requires a JSONL file, got directory {path}")
        findings.extend(audit_jsonl_rollout_path(path, profile=profile))
    elif resolved == "inspect":
        findings.extend(audit_inspect_eval_path(path, profile=profile))
    elif resolved == "swebench":
        findings.extend(audit_swebench_path(path, profile=profile))
    else:
        raise ValueError(f"unsupported trace format {resolved}")
    if profile == "trust-boundary":
        findings = [item for item in findings if "trust-boundary" in item.rule_id]
    deduped: list[TraceFinding] = []
    seen: set[tuple] = set()
    for item in sorted(findings, key=lambda f: (f.rule_id, f.trial or "", f.file or "", f.message)):
        key = (item.rule_id, item.trial, item.task, item.file, item.message)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return TraceAuditReport(path=str(path), findings=deduped)


def trace_audit_exit_code(report: TraceAuditReport) -> int:
    if any(item.level == "error" for item in report.findings):
        return 1
    return 0


def render_trace_summary(report: TraceAuditReport) -> str:
    lines = [
        f"honestenv audit-traces: {report.path}",
        f"findings: {len(report.findings)} "
        f"({sum(1 for f in report.findings if f.level == 'error')} errors, "
        f"{sum(1 for f in report.findings if f.level == 'warning')} warnings)",
        "",
    ]
    for item in report.findings:
        prefix = "ERROR" if item.level == "error" else "WARN"
        label = item.trial or item.file or "-"
        lines.append(f"[{prefix}] {item.rule_id} ({item.category}) trial={label}")
        lines.append(f"  {item.message}")
        if item.evidence:
            excerpt = item.evidence.replace("\n", " | ")
            lines.append(f"  evidence: {excerpt[:280]}")
    if not report.findings:
        lines.append("No findings.")
    return "\n".join(lines) + "\n"


def render_trace_markdown(report: TraceAuditReport) -> str:
    payload = report.as_dict()["summary"]
    lines = [
        "# honestenv audit-traces",
        "",
        f"- Path: `{report.path}`",
        f"- Findings: **{payload['total']}** ({payload['errors']} errors, {payload['warnings']} warnings)",
        "",
        "| Level | Rule | Category | Trial | Message |",
        "|---|---|---|---|---|",
    ]
    for item in report.findings:
        trial = item.trial or item.file or ""
        message = item.message.replace("|", "\\|")
        lines.append(f"| {item.level} | `{item.rule_id}` | {item.category} | `{trial}` | {message} |")
    if not report.findings:
        lines.append("| | | | | No findings |")
    lines.append("")
    return "\n".join(lines)