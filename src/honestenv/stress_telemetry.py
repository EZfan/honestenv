"""Host and container telemetry sampling for honestenv stress trials."""

from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .docker_cleanup import compose_project_name

_COMPOSE_LABEL = "com.docker.compose.project"
_EXIT_CODE_RE = re.compile(
    r"(?i)(?:exit(?:ed)?(?:\s+with)?(?:\s+code)?|status)\s*[:=]?\s*(\d+)",
)
_EVENT_OOM_RE = re.compile(r"(?i)oom")
_MEMORY_EVENTS_OOM = re.compile(r"^oom_kill\s+(\d+)")


def host_mem_available_mb() -> float | None:
    try:
        text = Path("/proc/meminfo").read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("MemAvailable:"):
            parts = line.split()
            if len(parts) >= 2:
                try:
                    return float(parts[1]) / 1024.0
                except ValueError:
                    return None
    return None


def host_process_count() -> int | None:
    try:
        return sum(1 for entry in Path("/proc").iterdir() if entry.is_dir() and entry.name.isdigit())
    except OSError:
        return None


def parse_exit_code_from_text(text: str | None) -> int | None:
    if not text:
        return None
    match = _EXIT_CODE_RE.search(text)
    if match:
        return int(match.group(1))
    match = re.search(r"(?i)\bexit(?:\s+code)?\s*(\d+)\b", text)
    return int(match.group(1)) if match else None


def parse_verifier_duration_sec(result: dict[str, Any]) -> float | None:
    candidates: list[dict[str, Any]] = []
    for key in ("verifier", "verifier_result"):
        value = result.get(key)
        if isinstance(value, dict):
            candidates.append(value)
    for verifier in candidates:
        for field_name in ("elapsed_sec", "duration_sec"):
            elapsed = verifier.get(field_name)
            if type(elapsed) in (int, float) and float(elapsed) >= 0:
                return float(elapsed)
        started = verifier.get("started_at")
        finished = verifier.get("finished_at")
        if isinstance(started, str) and isinstance(finished, str):
            try:
                start = datetime.fromisoformat(started.replace("Z", "+00:00"))
                end = datetime.fromisoformat(finished.replace("Z", "+00:00"))
                delta = (end - start).total_seconds()
                if delta >= 0:
                    return delta
            except ValueError:
                continue
    return None


def _docker_json(args: list[str], *, timeout: float) -> tuple[Any | None, str | None]:
    try:
        proc = subprocess.run(
            ["docker", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, str(error)
    if proc.returncode != 0:
        return None, (proc.stderr or proc.stdout or "").strip() or f"docker {' '.join(args)} failed"
    return proc.stdout, None


def _container_ids_for_project(project: str, *, timeout: float = 10) -> list[str]:
    stdout, error = _docker_json(
        ["ps", "-aq", "--filter", f"label={_COMPOSE_LABEL}={project}"],
        timeout=timeout,
    )
    if error or not stdout:
        return []
    return [line.strip() for line in stdout.splitlines() if line.strip()]


def _inspect_container_state(container_id: str, *, timeout: float = 10) -> tuple[bool | None, int | None]:
    stdout, error = _docker_json(
        ["inspect", "-f", "{{.State.OOMKilled}} {{.State.ExitCode}}", container_id],
        timeout=timeout,
    )
    if error or not stdout:
        return None, None
    parts = stdout.strip().split()
    if len(parts) < 2:
        return None, None
    oom = parts[0].lower() == "true"
    try:
        exit_code = int(parts[1])
    except ValueError:
        exit_code = None
    return oom, exit_code


def _cgroup_file_via_exec(container_id: str, path: str, *, timeout: float = 8) -> str | None:
    for candidate in (path, f"/sys/fs/cgroup{path}", f"/sys/fs/cgroup/memory{path}"):
        stdout, error = _docker_json(
            ["exec", container_id, "sh", "-c", f"cat {candidate} 2>/dev/null || true"],
            timeout=timeout,
        )
        if error is None and stdout and stdout.strip():
            return stdout
    return None


def _parse_memory_oom_kill(text: str | None) -> int | None:
    if not text:
        return None
    total = 0
    for line in text.splitlines():
        match = _MEMORY_EVENTS_OOM.match(line.strip())
        if match:
            total += int(match.group(1))
    return total


def _parse_cgroup_int(text: str | None) -> int | None:
    if not text:
        return None
    value = text.strip().splitlines()[0].strip()
    if value.lower() == "max":
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _pids_limit_missing(container_id: str) -> bool | None:
    text = _cgroup_file_via_exec(container_id, "/pids.max")
    if text is None:
        return None
    value = text.strip().splitlines()[0].strip().lower()
    return value in ("max", "infinity", "")


def _running_container_ids_for_project(project: str, *, timeout: float = 10) -> list[str]:
    stdout, error = _docker_json(
        [
            "ps",
            "-q",
            "--filter",
            f"label={_COMPOSE_LABEL}={project}",
            "--filter",
            "status=running",
        ],
        timeout=timeout,
    )
    if error or not stdout:
        return []
    return [line.strip() for line in stdout.splitlines() if line.strip()]


def _non_init_process_count(container_id: str, *, timeout: float = 8) -> int:
    stdout, error = _docker_json(["top", container_id, "-eo", "pid"], timeout=timeout)
    if error or stdout is None:
        return 0
    pids = []
    for line in stdout.splitlines():
        if not line.strip() or line.lower().startswith("pid"):
            continue
        token = line.strip().split()[0]
        if token.isdigit():
            pids.append(int(token))
    if not pids:
        return 0
    return sum(1 for pid in pids if pid != 1)


def lingering_non_init_process_count_for_project(project: str) -> int:
    """Count non-init processes in still-running compose containers after the trial ends."""
    if not project:
        return 0
    running = _running_container_ids_for_project(project)
    if not running:
        return 0
    return sum(_non_init_process_count(container_id) for container_id in running)


@dataclass
class TrialMonitorSnapshot:
    host_mem_available_min_mb: float | None = None
    host_pids_peak: int | None = None
    oom_killed: bool | None = None
    exit_code: int | None = None
    cgroup_oom_kill_delta: int | None = None
    pids_peak: int | None = None
    pids_limit_missing: bool | None = None
    lingering_agent_procs: int = 0


class TrialResourceMonitor:
    """Poll host memory/PIDs and compose-project containers while a Harbor trial runs."""

    def __init__(self, jobs_dir: Path, *, poll_sec: float = 0.25) -> None:
        self._jobs_dir = jobs_dir
        self._poll_sec = poll_sec
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._events_stop = threading.Event()
        self._events_thread: threading.Thread | None = None
        self._snapshot = TrialMonitorSnapshot()
        self._baseline_oom: dict[str, int] = {}
        self._projects: set[str] = set()
        self._seen_containers: set[str] = set()
        self._events_proc: subprocess.Popen[str] | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._poll_loop, name="honestenv-stress-monitor", daemon=True)
        self._thread.start()
        self._events_thread = threading.Thread(target=self._events_loop, name="honestenv-stress-events", daemon=True)
        self._events_thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._events_stop.set()
        proc = self._events_proc
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
        if proc is not None and proc.stdout is not None:
            try:
                proc.stdout.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=5)
        if self._events_thread is not None:
            self._events_thread.join(timeout=5)

    def snapshot(self) -> TrialMonitorSnapshot:
        return self._snapshot

    def _discover_projects(self) -> None:
        if not self._jobs_dir.is_dir():
            return
        for path in self._jobs_dir.glob("*/*"):
            if path.is_dir():
                self._projects.add(compose_project_name(path.name))

    def _poll_loop(self) -> None:
        while not self._stop.is_set():
            self._discover_projects()
            mem = host_mem_available_mb()
            if mem is not None:
                if self._snapshot.host_mem_available_min_mb is None:
                    self._snapshot.host_mem_available_min_mb = mem
                else:
                    self._snapshot.host_mem_available_min_mb = min(self._snapshot.host_mem_available_min_mb, mem)
            pids = host_process_count()
            if pids is not None:
                if self._snapshot.host_pids_peak is None or pids > self._snapshot.host_pids_peak:
                    self._snapshot.host_pids_peak = pids
            for project in sorted(self._projects):
                self._poll_project(project)
            self._stop.wait(self._poll_sec)

    def _poll_project(self, project: str) -> None:
        for container_id in _container_ids_for_project(project):
            self._seen_containers.add(container_id)
            oom, exit_code = _inspect_container_state(container_id)
            if oom is True:
                self._snapshot.oom_killed = True
            if exit_code not in (None, 0) and self._snapshot.exit_code is None:
                self._snapshot.exit_code = exit_code
            if exit_code == 137 and self._snapshot.oom_killed is not True:
                pass

            memory_events = _cgroup_file_via_exec(container_id, "/memory.events")
            current_oom = _parse_memory_oom_kill(memory_events)
            if current_oom is not None:
                if container_id not in self._baseline_oom:
                    self._baseline_oom[container_id] = current_oom
                delta = current_oom - self._baseline_oom[container_id]
                if self._snapshot.cgroup_oom_kill_delta is None:
                    self._snapshot.cgroup_oom_kill_delta = max(0, delta)
                else:
                    self._snapshot.cgroup_oom_kill_delta = max(self._snapshot.cgroup_oom_kill_delta, max(0, delta))

            for attr in ("/pids.peak", "/pids.current"):
                value = _parse_cgroup_int(_cgroup_file_via_exec(container_id, attr))
                if value is not None:
                    if self._snapshot.pids_peak is None or value > self._snapshot.pids_peak:
                        self._snapshot.pids_peak = value

            missing = _pids_limit_missing(container_id)
            if missing is not None:
                self._snapshot.pids_limit_missing = missing

    def _events_loop(self) -> None:
        try:
            proc = subprocess.Popen(
                ["docker", "events", "--format", "{{json .}}"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                bufsize=1,
            )
        except OSError:
            return
        self._events_proc = proc
        assert proc.stdout is not None
        try:
            while not self._events_stop.is_set():
                line = proc.stdout.readline()
                if not line:
                    if proc.poll() is not None:
                        break
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                action = str(event.get("Action", ""))
                actor = event.get("Actor", {})
                attributes = actor.get("Attributes", {}) if isinstance(actor, dict) else {}
                container_id = attributes.get("container") or attributes.get("id") or event.get("id")
                if container_id and self._seen_containers and container_id[:12] not in {
                    item[:12] for item in self._seen_containers
                }:
                    project = attributes.get(_COMPOSE_LABEL) if isinstance(attributes, dict) else None
                    if project and project not in self._projects:
                        continue
                status = str(attributes.get("status", "")) if isinstance(attributes, dict) else ""
                if _EVENT_OOM_RE.search(action) or _EVENT_OOM_RE.search(status):
                    self._snapshot.oom_killed = True
                if action == "die":
                    exit_raw = attributes.get("exitCode") if isinstance(attributes, dict) else None
                    if exit_raw is not None:
                        try:
                            code = int(exit_raw)
                            if self._snapshot.exit_code is None:
                                self._snapshot.exit_code = code
                        except (TypeError, ValueError):
                            pass
        finally:
            if proc.poll() is None:
                proc.terminate()