#!/usr/bin/env python3
"""Run honestenv audit from the composite GitHub Action."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path


TRUE_VALUES = {"1", "true", "yes", "on"}


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def is_true(value: str) -> bool:
    return value.strip().lower() in TRUE_VALUES


def workdir() -> Path:
    return Path(env("RUNNER_TEMP") or env("TMPDIR") or "/tmp")


def write_github_output(values: dict[str, str]) -> None:
    path = env("GITHUB_OUTPUT")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as output:
        for key, value in values.items():
            output.write(f"{key}={value}\n")


def append_step_summary(summary_path: Path) -> None:
    destination = env("GITHUB_STEP_SUMMARY")
    if not destination:
        return
    text = summary_path.read_text(encoding="utf-8")
    with open(destination, "a", encoding="utf-8") as output:
        output.write(text)
        if not text.endswith("\n"):
            output.write("\n")
        output.write("\n")


def overall_verdict(state_path: Path, code: int) -> str:
    fallback = "error" if code == 2 else ("clean" if code == 0 else "failed")
    if not state_path.is_file():
        return fallback
    try:
        state = json.loads(state_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return fallback
    if not isinstance(state, dict):
        return fallback
    try:
        from honestenv.runtime_audit import overall_verdict as classify
        return classify(state)
    except Exception:
        verdicts = state.get("verdicts")
        if isinstance(verdicts, dict) and verdicts:
            return str(next(iter(verdicts.values())))
        return fallback


def build_command(out_path: Path, summary_path: Path, evidence_dir: str) -> list[str]:
    profile = env("PROFILE", "audit")
    tier = env("TIER", "full")
    command = [
        "honestenv", "audit", env("TASK_PATH"),
        "--profile", profile,
        "--tier", tier,
        "--out", str(out_path),
        "--summary-md", str(summary_path),
    ]
    if profile == "audit" and tier in ("docker", "full"):
        command.extend(["--runtime-network", env("RUNTIME_NETWORK", "auto")])
    timeout = env("TIMEOUT").strip()
    if timeout:
        command.extend(["--timeout", timeout])
    workers = env("WORKERS").strip()
    if workers:
        command.extend(["--workers", workers])
    task_timeout = env("TASK_TIMEOUT_SEC").strip()
    if task_timeout:
        command.extend(["--task-timeout-sec", task_timeout])
    if is_true(env("NO_ORACLE")) or not is_true(env("ORACLE", "true")):
        command.append("--no-oracle")
    if evidence_dir:
        command.extend(["--evidence-dir", evidence_dir])
    adversarial = env("ADVERSARIAL").strip()
    if adversarial and adversarial != "off":
        command.extend(["--adversarial", adversarial])
        mode = env("ADVERSARIAL_MODE", "black-box").strip() or "black-box"
        command.extend(["--adversarial-mode", mode])
        model = env("ADVERSARIAL_MODEL").strip()
        if model:
            command.extend(["--adversarial-model", model])
        base_url = env("ADVERSARIAL_BASE_URL").strip()
        if base_url:
            command.extend(["--adversarial-base-url", base_url])
        key_env = env("ADVERSARIAL_API_KEY_ENV").strip()
        if key_env:
            command.extend(["--adversarial-api-key-env", key_env])
    extra = env("EXTRA_ARGS").strip()
    if extra:
        command.extend(shlex.split(extra))
    return command


def main() -> int:
    action_path = env("ACTION_PATH") or env("GITHUB_ACTION_PATH")
    if not action_path:
        print("honestenv action: ACTION_PATH is required", file=sys.stderr)
        return 2
    install = subprocess.run(
        [sys.executable, "-m", "pip", "install", action_path],
        check=False,
    )
    if install.returncode:
        return install.returncode

    out_path = Path(env("OUT_PATH") or workdir() / "honestenv-audit-state.json")
    summary_path = Path(env("SUMMARY_PATH") or workdir() / "honestenv-audit-summary.md")
    evidence_dir = env("EVIDENCE_DIR").strip()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    if evidence_dir:
        Path(evidence_dir).mkdir(parents=True, exist_ok=True)

    completed = subprocess.run(build_command(out_path, summary_path, evidence_dir), check=False)
    code = completed.returncode

    if not summary_path.is_file():
        summary_path.write_text(
            "# honestenv audit\n\n"
            f"Audit exited with code {code} before a summary was written.\n\n"
            "Overall verdict: `error`\n",
            encoding="utf-8",
        )
    append_step_summary(summary_path)
    write_github_output({
        "verdict": overall_verdict(out_path, code),
        "summary-path": str(summary_path),
        "evidence-dir": evidence_dir,
    })
    return code


if __name__ == "__main__":
    sys.exit(main())
