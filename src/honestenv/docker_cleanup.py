"""Docker container helpers for runtime audits."""

from __future__ import annotations

import subprocess


def list_container_ids() -> set[str]:
    """Return all container IDs visible to the local Docker daemon."""
    try:
        result = subprocess.run(
            ["docker", "ps", "-aq"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return set()
    if result.returncode:
        return set()
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def remove_containers(container_ids: set[str], *, timeout: float = 60) -> tuple[bool, str]:
    """Force-remove the given containers. Missing containers are treated as success."""
    if not container_ids:
        return True, ""
    ordered = sorted(container_ids)
    try:
        result = subprocess.run(
            ["docker", "rm", "-f", *ordered],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)
    stderr = result.stderr or ""
    if result.returncode == 0:
        return True, ""
    if all("No such container" in line for line in stderr.splitlines() if line.strip()):
        return True, ""
    return False, stderr


def cleanup_new_containers(before: set[str], *, timeout: float = 60) -> tuple[bool, str]:
    """Remove containers created after ``before`` was sampled."""
    after = list_container_ids()
    created = after - before
    if not created:
        return True, ""
    return remove_containers(created, timeout=timeout)