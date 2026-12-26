#!/usr/bin/env python3
"""Run honestenv check, audit-traces, or rl-gate from the root composite GitHub Action."""

from __future__ import annotations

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
        output.writelines(f"{key}={value}\n" for key, value in values.items())


def append_step_summary(summary_path: Path) -> None:
    destination = env("GITHUB_STEP_SUMMARY")
    if not destination or not summary_path.is_file():
        return
    text = summary_path.read_text(encoding="utf-8")
    with open(destination, "a", encoding="utf-8") as output:
        output.write(text)
        if not text.endswith("\n"):
            output.write("\n")
        output.write("\n")


def repo_root(action_path: Path) -> Path:
    """Repository root: parent of the `ci/` action directory (or action root itself)."""
    resolved = action_path.resolve()
    if resolved.name == "ci":
        return resolved.parent
    return resolved


def install_honestenv() -> None:
    action_path = Path(env("ACTION_PATH"))
    package_root = repo_root(action_path)
    version = env("HONESTENV_VERSION", "").strip()
    if version.lower() == "local" or not version:
        subprocess.check_call([sys.executable, "-m", "pip", "install", str(package_root)])
        return
    subprocess.check_call([sys.executable, "-m", "pip", "install", f"honestenv=={version}"])


def build_command(*, sarif_path: Path | None, summary_path: Path) -> list[str]:
    command = env("COMMAND", "check").strip() or "check"
    target = env("TARGET", ".")
    args = env("ARGS", "").strip()
    pieces = ["honestenv", command, target]
    if command == "audit-traces":
        pieces.extend(["--md", str(summary_path)])
        if sarif_path is not None:
            pieces.extend(["--sarif", str(sarif_path)])
        if is_true(env("GITHUB_ANNOTATIONS", "true")):
            pieces.append("--github-annotations")
    elif command == "rl-gate":
        if sarif_path is not None:
            pieces.extend(["--format", "sarif", "--out", str(sarif_path)])
        else:
            pieces.extend(["--format", "markdown", "--out", str(summary_path)])
    if args:
        pieces.extend(shlex.split(args))
    return pieces


def main() -> int:
    summary_path = workdir() / "honestenv-summary.md"
    sarif_value = env("SARIF_FILE", "").strip()
    sarif_path = Path(sarif_value) if sarif_value else None
    if sarif_path is not None:
        sarif_path.parent.mkdir(parents=True, exist_ok=True)
    install_honestenv()
    cmd = build_command(sarif_path=sarif_path, summary_path=summary_path)
    completed = subprocess.run(cmd, check=False)
    exit_code = int(completed.returncode)
    if summary_path.is_file():
        append_step_summary(summary_path)
    outputs = {
        "exit-code": str(exit_code),
        "summary": str(summary_path),
    }
    if sarif_path is not None:
        outputs["sarif-file"] = str(sarif_path.resolve())
    write_github_output(outputs)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())