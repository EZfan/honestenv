"""Trial-scoped Docker cleanup for Harbor runtime audits."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

_COMPOSE_PROJECT_LABEL = "com.docker.compose.project"


def compose_project_name(trial_name: str) -> str:
    """Match Harbor Docker compose project names for ``{trial_name}__env`` sessions."""
    session_id = f"{trial_name}__env"
    name = session_id.lower()
    if not re.match(r"^[a-z0-9]", name):
        name = "0" + name
    return re.sub(r"[^a-z0-9_-]", "-", name)


def trial_names_in_jobs(jobs_dir: Path) -> list[str]:
    """Return Harbor trial directory names under ``jobs/<job>/<trial>/``."""
    if not jobs_dir.is_dir():
        return []
    names = {path.name for path in jobs_dir.glob("*/*") if path.is_dir()}
    return sorted(names)


def _run_docker(args: list[str], *, timeout: float) -> tuple[subprocess.CompletedProcess | None, str | None]:
    try:
        result = subprocess.run(
            ["docker", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, str(error)
    if result.returncode != 0:
        stderr = (result.stderr or result.stdout or "").strip()
        return result, stderr or f"docker {' '.join(args)} failed"
    return result, None


def _ids_from_ps_output(stdout: str) -> set[str]:
    return {line.strip() for line in stdout.splitlines() if line.strip()}


def resources_for_compose_project(project: str, *, timeout: float = 30) -> tuple[set[str], set[str], str | None]:
    """List container and network IDs for one compose project. Fail closed on docker errors."""
    if not project:
        return set(), set(), "missing compose project name"
    containers, error = _run_docker(
        ["ps", "-aq", "--filter", f"label={_COMPOSE_PROJECT_LABEL}={project}"],
        timeout=timeout,
    )
    if error:
        return set(), set(), error
    container_ids = _ids_from_ps_output(containers.stdout or "")
    networks, error = _run_docker(
        ["network", "ls", "-q", "--filter", f"label={_COMPOSE_PROJECT_LABEL}={project}"],
        timeout=timeout,
    )
    if error:
        return set(), set(), error
    network_ids = _ids_from_ps_output(networks.stdout or "")
    return container_ids, network_ids, None


def volumes_for_compose_project(project: str, *, timeout: float = 30) -> tuple[set[str], str | None]:
    """List volume IDs for one compose project."""
    if not project:
        return set(), "missing compose project name"
    volumes, error = _run_docker(
        ["volume", "ls", "-q", "--filter", f"label={_COMPOSE_PROJECT_LABEL}={project}"],
        timeout=timeout,
    )
    if error:
        return set(), error
    return _ids_from_ps_output(volumes.stdout or ""), None


def list_compose_project_resources(
    project: str, *, timeout: float = 30
) -> tuple[set[str], set[str], set[str], str | None]:
    """Return container, network, and volume IDs labeled for one compose project."""
    containers, networks, error = resources_for_compose_project(project, timeout=timeout)
    if error:
        return set(), set(), set(), error
    volumes, verr = volumes_for_compose_project(project, timeout=timeout)
    if verr:
        return containers, networks, set(), verr
    return containers, networks, volumes, None


def _remove_ids(command: list[str], resource_ids: set[str], *, timeout: float) -> tuple[bool, str]:
    if not resource_ids:
        return True, ""
    ordered = sorted(resource_ids)
    result, error = _run_docker([*command, *ordered], timeout=timeout)
    if error:
        return False, error
    stderr = (result.stderr or "").strip() if result else ""
    if result and result.returncode == 0:
        return True, ""
    if stderr and all(
        "No such container" in line or "no such container" in line.lower()
        or "No such network" in line or "no such network" in line.lower()
        for line in stderr.splitlines() if line.strip()
    ):
        return True, ""
    return False, stderr or f"docker {' '.join(command)} failed"


def cleanup_compose_project(project: str, *, timeout: float = 60) -> tuple[bool, str]:
    """Remove containers and networks belonging to one Harbor compose project."""
    container_ids, network_ids, error = resources_for_compose_project(project, timeout=min(timeout, 30))
    if error:
        return False, error
    ok, message = _remove_ids(["rm", "-f"], container_ids, timeout=timeout)
    if not ok:
        return False, message
    ok, message = _remove_ids(["network", "rm"], network_ids, timeout=timeout)
    return ok, message


def cleanup_trial_resources(jobs_dir: Path, *, timeout: float = 60) -> tuple[bool, str]:
    """Remove Docker resources for trials recorded under ``jobs_dir`` only."""
    messages = []
    for trial_name in trial_names_in_jobs(jobs_dir):
        ok, message = cleanup_compose_project(compose_project_name(trial_name), timeout=timeout)
        if not ok:
            messages.append(f"{trial_name}: {message}")
    if messages:
        return False, "; ".join(messages)
    return True, ""