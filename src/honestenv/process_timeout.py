"""Run subprocess commands with process-group timeouts."""

from __future__ import annotations

import os
import signal
import subprocess
import time

TERM_GRACE_SEC = 5.0


def terminate_process_group(proc: subprocess.Popen, grace: float = TERM_GRACE_SEC) -> None:
    if proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        proc.terminate()
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            return
        time.sleep(0.05)
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        try:
            proc.kill()
        except ProcessLookupError:
            pass
    proc.wait()


def run_with_timeout(
    argv,
    *,
    timeout: float,
    grace: float = TERM_GRACE_SEC,
    cwd=None,
    process_slot: dict | None = None,
) -> tuple[subprocess.CompletedProcess | None, BaseException | None]:
    """Run ``argv`` in a new session and enforce a wall-clock timeout."""
    proc = subprocess.Popen(
        list(argv),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        errors="replace",
        cwd=cwd,
        start_new_session=True,
    )
    if process_slot is not None:
        process_slot["proc"] = proc
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        return subprocess.CompletedProcess(list(argv), proc.returncode, stdout, stderr), None
    except subprocess.TimeoutExpired as error:
        terminate_process_group(proc, grace)
        return None, error
    finally:
        if process_slot is not None:
            process_slot["proc"] = None