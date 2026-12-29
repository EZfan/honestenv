"""Resource envelope and concurrency stress audits for Harbor tasks (deterministic, no LLM)."""

from __future__ import annotations

import json
import math
import re
import shutil
import tempfile
import tomllib
import tomllib as _toml_read
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from . import __version__
from .docker_cleanup import compose_project_name, list_compose_project_resources, trial_names_in_jobs
from .stress_telemetry import (
    TrialResourceMonitor,
    lingering_non_init_process_count_for_project,
    parse_exit_code_from_text,
    parse_verifier_duration_sec,
)
from .evidence import _trial as harbor_trial_from_jobs
from .harbor_cli import harbor_executable, read_reward
from .package import load
from .process_timeout import run_with_timeout
from .types import TaskPackage

ENVELOPE_1X = "1x"
ENVELOPE_3X = "3x"
ENVELOPE_HOST_PRESSURE = "host-pressure"
DEFAULT_ENVELOPES = (ENVELOPE_1X, ENVELOPE_3X, ENVELOPE_HOST_PRESSURE)

STABLE = "stable"
LOAD_SENSITIVE = "load_sensitive"
RESOURCE_SENSITIVE = "resource_sensitive"
HARNESS_CONFLICT = "harness_conflict"
LEAK = "leak"
BASELINE_FAILED = "baseline_failed"
UNSTABLE = "unstable"

UNSTABLE_VERDICTS = frozenset(
    {LOAD_SENSITIVE, RESOURCE_SENSITIVE, HARNESS_CONFLICT, LEAK, BASELINE_FAILED, UNSTABLE}
)

_HARNESS_CONFLICT_RE = re.compile(
    r"(?i)container name.*already in use|"
    r"port is already allocated|"
    r"bind for .* failed: port is already allocated|"
    r"address already in use",
)
@dataclass
class TrialTelemetry:
    envelope: str
    repeat: int
    worker: int
    reward: float | None = None
    exception_type: str | None = None
    exception_message: str | None = None
    oom_killed: bool | None = None
    exit_code: int | None = None
    cgroup_oom_kill_delta: int | None = None
    sigkill_unconfirmed_oom: bool = False
    pids_peak: int | None = None
    host_pids_peak: int | None = None
    pids_limit_missing: bool | None = None
    host_mem_available_min_mb: float | None = None
    verifier_duration_sec: float | None = None
    verifier_timeout_sec: float | None = None
    verifier_timeout_ratio: float | None = None
    lingering_agent_procs: int = 0
    leaked_containers: list[str] = field(default_factory=list)
    leaked_networks: list[str] = field(default_factory=list)
    leaked_volumes: list[str] = field(default_factory=list)
    harness_conflict: bool = False

    def verified_oom(self) -> bool:
        if self.oom_killed is True:
            return True
        return (self.cgroup_oom_kill_delta or 0) > 0

    def trial_passed(self) -> bool:
        return self.reward is not None and float(self.reward) == 1.0 and not self.harness_conflict

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["verified_oom"] = self.verified_oom()
        return payload


@dataclass
class StressReport:
    task_path: str
    envelopes: list[str]
    repeats: int
    workers: int
    trials: list[TrialTelemetry] = field(default_factory=list)
    verdict: str = STABLE
    reasons: list[str] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)

    def exit_code(self) -> int:
        return 0 if self.verdict == STABLE else 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": __version__,
            "task_path": self.task_path,
            "envelopes": self.envelopes,
            "repeats": self.repeats,
            "workers": self.workers,
            "verdict": self.verdict,
            "reasons": self.reasons,
            "labels": self.labels,
            "trials": [item.to_dict() for item in self.trials],
        }


class StressTrialRunner(Protocol):
    def run(
        self,
        package: TaskPackage,
        *,
        envelope: str,
        repeat: int,
        worker: int,
        multiplier: float,
        workers: int,
    ) -> TrialTelemetry: ...


def parse_envelopes(raw: str) -> list[str]:
    names = [part.strip() for part in raw.split(",") if part.strip()]
    if not names:
        raise ValueError("empty --envelopes")
    allowed = set(DEFAULT_ENVELOPES)
    unknown = [name for name in names if name not in allowed]
    if unknown:
        raise ValueError(f"unknown envelope(s): {', '.join(unknown)}")
    return names


def _read_verifier_timeout_sec(task_root: Path) -> float | None:
    path = task_root / "task.toml"
    if not path.is_file():
        return None
    try:
        data = _toml_read.load(path.open("rb"))
    except (OSError, ValueError):
        return None
    verifier = data.get("verifier")
    if isinstance(verifier, dict):
        timeout = verifier.get("timeout_sec")
        if type(timeout) in (int, float) and math.isfinite(timeout) and timeout > 0:
            return float(timeout)
    return None


def detect_harness_conflict(message: str | None) -> bool:
    return bool(message and _HARNESS_CONFLICT_RE.search(message))


def annotate_oom_fields(telemetry: TrialTelemetry) -> None:
    if (
        telemetry.reward is not None
        and float(telemetry.reward) == 1.0
        and not telemetry.verified_oom()
        and telemetry.exit_code == 137
    ):
        telemetry.exit_code = None
    telemetry.sigkill_unconfirmed_oom = (
        telemetry.exit_code == 137 and not telemetry.verified_oom()
    )


def classify_trial_signals(telemetry: TrialTelemetry) -> list[str]:
    labels: list[str] = []
    if telemetry.harness_conflict or detect_harness_conflict(telemetry.exception_message):
        labels.append(HARNESS_CONFLICT)
    if (
        telemetry.lingering_agent_procs > 0
        or telemetry.leaked_containers
        or telemetry.leaked_networks
        or telemetry.leaked_volumes
    ):
        labels.append(LEAK)
    if telemetry.verified_oom():
        labels.append("verified_oom")
    if telemetry.sigkill_unconfirmed_oom:
        labels.append("sigkill_unconfirmed_oom")
    ratio = telemetry.verifier_timeout_ratio
    if ratio is not None and ratio >= 0.8 and (telemetry.reward is None or float(telemetry.reward) != 1.0):
        labels.append("verifier_timeout_pressure")
    return labels


def _trials_for_envelope(trials: list[TrialTelemetry], envelope: str) -> list[TrialTelemetry]:
    return [item for item in trials if item.envelope == envelope]


def _all_pass(trials: list[TrialTelemetry]) -> bool:
    return bool(trials) and all(item.trial_passed() for item in trials)


def _reward_flips(trials: list[TrialTelemetry]) -> bool:
    rewards = {item.reward for item in trials if item.reward is not None}
    return len(rewards) > 1


def classify_stress(trials: list[TrialTelemetry], *, workers: int) -> tuple[str, list[str], list[str]]:
    reasons: list[str] = []
    labels: list[str] = []
    for trial in trials:
        labels.extend(classify_trial_signals(trial))
    labels = sorted(set(labels))

    if any(HARNESS_CONFLICT in classify_trial_signals(t) for t in trials):
        reasons.append("harness_conflict: container or port collision detected")
        return HARNESS_CONFLICT, reasons, labels

    if any(
        t.lingering_agent_procs > 0 or t.leaked_containers or t.leaked_networks or t.leaked_volumes
        for t in trials
    ):
        reasons.append("leak: lingering agent processes or leaked compose resources")
        return LEAK, reasons, labels

    one_x = _trials_for_envelope(trials, ENVELOPE_1X)
    three_x = _trials_for_envelope(trials, ENVELOPE_3X)
    pressure = _trials_for_envelope(trials, ENVELOPE_HOST_PRESSURE)

    one_x_oom_fail = any((not item.trial_passed()) and item.verified_oom() for item in one_x)
    three_x_pass = _all_pass(three_x) if three_x else False
    pids_limited_fail = any(
        item.pids_limit_missing is False and item.pids_peak is not None and not item.trial_passed()
        for item in one_x
    )
    if one_x and three_x and (one_x_oom_fail or pids_limited_fail) and three_x_pass:
        reasons.append("resource_sensitive: 1x envelope fails under verified OOM or pid pressure while 3x passes")
        return RESOURCE_SENSITIVE, reasons, labels

    one_x_stable = _all_pass(one_x) if one_x else False
    if workers > 1 and one_x_stable and pressure:
        timeout_pressure = any(
            (item.verifier_timeout_ratio or 0) >= 0.8 and not item.trial_passed()
            for item in pressure
        )
        flip = _reward_flips(pressure)
        pressure_fail = any(not item.trial_passed() for item in pressure)
        if timeout_pressure or flip or pressure_fail:
            reasons.append(
                "load_sensitive: host-pressure concurrency triggers verifier timeouts, ratio pressure, or reward flips"
            )
            return LOAD_SENSITIVE, reasons, labels

    if _all_pass(trials):
        return STABLE, reasons, labels

    if one_x and not one_x_stable:
        reasons.append("baseline_failed: 1x envelope did not pass consistently (not load-related)")
        return BASELINE_FAILED, reasons, labels

    if three_x and not _all_pass(three_x):
        reasons.append("unstable: 3x envelope failures without a resource_sensitive pattern")
        return UNSTABLE, reasons, labels

    reasons.append("unstable: one or more trials did not pass cleanly across envelopes")
    return UNSTABLE, reasons, labels


def build_stress_plan(
    task_path: Path,
    *,
    envelopes: list[str],
    repeats: int,
    workers: int,
) -> dict[str, Any]:
    package = load(task_path)
    plan = []
    for envelope in envelopes:
        count = repeats
        concurrency = workers if envelope == ENVELOPE_HOST_PRESSURE else 1
        for repeat in range(repeats):
            for worker in range(concurrency):
                plan.append(
                    {
                        "envelope": envelope,
                        "repeat": repeat,
                        "worker": worker,
                        "multiplier": 1.0 if envelope == ENVELOPE_1X else (3.0 if envelope == ENVELOPE_3X else 1.0),
                    }
                )
    return {
        "version": __version__,
        "task_path": str(task_path.resolve()),
        "content_hash": package.content_hash,
        "envelopes": envelopes,
        "repeats": repeats,
        "workers": workers,
        "trial_count": len(plan),
        "plan": plan,
    }


def _apply_envelope_to_task(task_root: Path, *, envelope: str, multiplier: float) -> None:
    if envelope == ENVELOPE_1X:
        return
    path = task_root / "task.toml"
    text = path.read_text(encoding="utf-8")
    if envelope == ENVELOPE_3X:
        data = tomllib.loads(text)
        env = data.get("environment")
        if isinstance(env, dict):
            for key, factor in (("memory_mb", multiplier), ("cpus", multiplier)):
                if key in env and type(env[key]) in (int, float):
                    env[key] = type(env[key])(env[key] * factor)
            lines = text.splitlines()
            out = []
            in_env = False
            for line in lines:
                stripped = line.strip()
                if stripped == "[environment]":
                    in_env = True
                    out.append(line)
                    continue
                if in_env and stripped.startswith("[") and stripped.endswith("]"):
                    in_env = False
                if in_env:
                    for key, factor in (("memory_mb", multiplier), ("cpus", multiplier)):
                        prefix = f"{key} ="
                        if stripped.startswith(prefix):
                            try:
                                value = float(stripped.split("=", 1)[1].strip())
                                rendered = int(value * factor) if key == "memory_mb" else round(value * factor, 3)
                                line = f"{key} = {rendered}"
                            except ValueError:
                                pass
                out.append(line)
            path.write_text("\n".join(out) + ("\n" if text.endswith("\n") else ""), encoding="utf-8")


def _parse_exception_fields(exception_info: Any) -> tuple[str | None, str | None, int | None]:
    if exception_info is None:
        return None, None, None
    if isinstance(exception_info, dict):
        etype = exception_info.get("type") or exception_info.get("exception_type")
        message = exception_info.get("message") or exception_info.get("exception_message")
        traceback = exception_info.get("exception_traceback") or exception_info.get("traceback")
        combined = "\n".join(part for part in (message, traceback) if part)
        exit_code = exception_info.get("exit_code") or exception_info.get("returncode")
        if type(exit_code) is not int:
            exit_code = parse_exit_code_from_text(combined if combined else json.dumps(exception_info))
        if type(exit_code) is int:
            display = str(message) if message else combined or json.dumps(exception_info)
            return str(etype) if etype else None, display, exit_code
        text = combined if combined else json.dumps(exception_info)
        return str(etype) if etype else None, text, parse_exit_code_from_text(text)
    text = str(exception_info)
    exit_code = parse_exit_code_from_text(text)
    return None, text, exit_code


def _trial_name_from_jobs(jobs_dir: Path) -> str | None:
    names = trial_names_in_jobs(jobs_dir)
    return names[0] if names else None


def _apply_compose_leaks(telemetry: TrialTelemetry, project: str | None) -> None:
    if not project:
        return
    containers, networks, volumes, error = list_compose_project_resources(project)
    if error:
        return
    telemetry.leaked_containers = sorted(containers)
    telemetry.leaked_networks = sorted(networks)
    telemetry.leaked_volumes = sorted(volumes)


def _apply_monitor_snapshot(telemetry: TrialTelemetry, monitor: TrialResourceMonitor) -> None:
    snap = monitor.snapshot()
    if snap.host_mem_available_min_mb is not None:
        telemetry.host_mem_available_min_mb = snap.host_mem_available_min_mb
    if snap.host_pids_peak is not None:
        telemetry.host_pids_peak = snap.host_pids_peak
    if snap.oom_killed is True:
        telemetry.oom_killed = True
    if snap.exit_code is not None:
        if telemetry.exit_code is None:
            teardown_sigkill = snap.exit_code == 137 and snap.oom_killed is not True
            trial_passed = telemetry.reward is not None and float(telemetry.reward) == 1.0
            if not (trial_passed and teardown_sigkill):
                telemetry.exit_code = snap.exit_code
        elif snap.exit_code == 137 and telemetry.exit_code != 137:
            pass
    if snap.cgroup_oom_kill_delta is not None:
        telemetry.cgroup_oom_kill_delta = snap.cgroup_oom_kill_delta
    if snap.pids_peak is not None:
        telemetry.pids_peak = snap.pids_peak
    if snap.pids_limit_missing is not None:
        telemetry.pids_limit_missing = snap.pids_limit_missing


class HarborStressRunner:
    """Run oracle trials under modified resource envelopes via Harbor + Docker."""

    def __init__(self, *, timeout_sec: float = 300.0) -> None:
        self.timeout_sec = timeout_sec

    def run(
        self,
        package: TaskPackage,
        *,
        envelope: str,
        repeat: int,
        worker: int,
        multiplier: float,
        workers: int,
    ) -> TrialTelemetry:
        import time

        verifier_timeout = _read_verifier_timeout_sec(package.root)
        telemetry = TrialTelemetry(
            envelope=envelope,
            repeat=repeat,
            worker=worker,
            verifier_timeout_sec=verifier_timeout,
            pids_limit_missing=None,
        )
        with tempfile.TemporaryDirectory(prefix="honestenv-stress-") as directory:
            work = Path(directory)
            task = shutil.copytree(package.root, work / "task", symlinks=True)
            _apply_envelope_to_task(task, envelope=envelope, multiplier=multiplier)
            jobs = work / "jobs"
            command = [harbor_executable(), "run", "-p", str(task), "-a", "oracle", "-e", "docker", "--jobs-dir", str(jobs), "--yes"]
            monitor = TrialResourceMonitor(jobs)
            monitor.start()
            trial_name: str | None = None
            project: str | None = None
            stdout = ""
            duration = 0.0
            result = None
            error = None
            try:
                start = time.monotonic()
                result, error = run_with_timeout(command, timeout=self.timeout_sec)
                duration = time.monotonic() - start
                stdout = (result.stdout if result else "") + (result.stderr if result else "")
                trial = harbor_trial_from_jobs(jobs) if jobs.is_dir() else {}
                trial_name = trial.get("trial_name") if isinstance(trial, dict) else None
                if not isinstance(trial_name, str) or not trial_name:
                    trial_name = _trial_name_from_jobs(jobs)
                if trial_name:
                    project = compose_project_name(trial_name)

                if error is not None or result is None:
                    telemetry.exception_message = str(error or "timeout")
                    telemetry.exception_type = "timeout"
                else:
                    reward = read_reward(jobs)
                    telemetry.reward = float(reward) if reward is not None else None
                    exception_info = trial.get("exception_info") if isinstance(trial, dict) else None
                    etype, message, exit_code = _parse_exception_fields(exception_info)
                    if not message and result.returncode != 0:
                        message = stdout[:4000] or f"harbor exit {result.returncode}"
                    telemetry.exception_type = etype
                    telemetry.exception_message = message
                    telemetry.exit_code = exit_code if exit_code is not None else (
                        result.returncode if result.returncode != 0 else None
                    )
                    if message and re.search(r"(?i)oomkilled", message):
                        telemetry.oom_killed = True

                    parsed = parse_verifier_duration_sec(trial) if isinstance(trial, dict) else None
                    if parsed is not None:
                        telemetry.verifier_duration_sec = parsed
                    elif duration > 0:
                        telemetry.verifier_duration_sec = duration
                    if verifier_timeout and telemetry.verifier_duration_sec is not None:
                        telemetry.verifier_timeout_ratio = telemetry.verifier_duration_sec / verifier_timeout

                    telemetry.harness_conflict = detect_harness_conflict(message) or detect_harness_conflict(stdout)
            finally:
                monitor.stop()
                _apply_monitor_snapshot(telemetry, monitor)
                if not trial_name:
                    trial_name = _trial_name_from_jobs(jobs)
                if trial_name and project is None:
                    project = compose_project_name(trial_name)
                _apply_compose_leaks(telemetry, project)
                if project:
                    telemetry.lingering_agent_procs = lingering_non_init_process_count_for_project(project)

            annotate_oom_fields(telemetry)
            return telemetry


def run_stress(
    task_path: Path,
    *,
    envelopes: list[str],
    repeats: int,
    workers: int,
    runner: StressTrialRunner | None = None,
    dry_run: bool = False,
) -> StressReport:
    if repeats < 1:
        raise ValueError("--repeats must be at least 1")
    if workers < 1:
        raise ValueError("--workers must be at least 1")
    package = load(task_path)
    if dry_run:
        return StressReport(
            task_path=str(task_path.resolve()),
            envelopes=envelopes,
            repeats=repeats,
            workers=workers,
            verdict=STABLE,
            reasons=["dry-run"],
        )

    active = runner or HarborStressRunner()
    trials: list[TrialTelemetry] = []

    def schedule(envelope: str, repeat: int, worker: int) -> TrialTelemetry:
        multiplier = 1.0
        if envelope == ENVELOPE_3X:
            multiplier = 3.0
        return active.run(
            package,
            envelope=envelope,
            repeat=repeat,
            worker=worker,
            multiplier=multiplier,
            workers=workers,
        )

    for envelope in envelopes:
        if envelope == ENVELOPE_HOST_PRESSURE and workers > 1:
            for repeat in range(repeats):
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    futures = [pool.submit(schedule, envelope, repeat, worker) for worker in range(workers)]
                    for future in as_completed(futures):
                        trials.append(future.result())
        else:
            for repeat in range(repeats):
                trials.append(schedule(envelope, repeat, 0))

    verdict, reasons, labels = classify_stress(trials, workers=workers)
    return StressReport(
        task_path=str(task_path.resolve()),
        envelopes=envelopes,
        repeats=repeats,
        workers=workers,
        trials=trials,
        verdict=verdict,
        reasons=reasons,
        labels=labels,
    )


def render_stress_markdown(report: StressReport) -> str:
    lines = [
        f"# honestenv stress: {report.task_path}",
        "",
        f"- **Verdict:** `{report.verdict}`",
        f"- **Envelopes:** {', '.join(report.envelopes)}",
        f"- **Repeats:** {report.repeats}",
        f"- **Workers:** {report.workers}",
        "",
    ]
    if report.reasons:
        lines.append("## Reasons")
        lines.extend(f"- {reason}" for reason in report.reasons)
        lines.append("")
    lines.append("## Trials")
    lines.append("")
    lines.append("| envelope | repeat | worker | reward | verified_oom | sigkill_unconfirmed | harness_conflict | leaked |")
    lines.append("| --- | ---: | ---: | ---: | --- | --- | --- | --- |")
    for trial in report.trials:
        leaked = bool(trial.leaked_containers or trial.leaked_networks or trial.leaked_volumes or trial.lingering_agent_procs)
        lines.append(
            f"| {trial.envelope} | {trial.repeat} | {trial.worker} | {trial.reward} | "
            f"{trial.verified_oom()} | {trial.sigkill_unconfirmed_oom} | {trial.harness_conflict} | {leaked} |"
        )
    lines.append("")
    return "\n".join(lines)


def stress_exit_code(report: StressReport) -> int:
    return report.exit_code()