#!/usr/bin/env python3
"""Run honestenv check, audit-traces, or rl-gate from the root composite GitHub Action."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

TRUE_VALUES = {"1", "true", "yes", "on"}
COMMENT_MARKER = "<!-- honestenv-ci-summary -->"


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


def _base_command() -> list[str]:
    command = env("COMMAND", "check").strip() or "check"
    target = env("TARGET", ".")
    args = env("ARGS", "").strip()
    pieces = ["honestenv", command, target]
    if args:
        pieces.extend(shlex.split(args))
    return pieces


def build_command(*, sarif_path: Path | None, summary_path: Path) -> list[str]:
    command = env("COMMAND", "check").strip() or "check"
    pieces = _base_command()
    if command == "audit-traces":
        pieces.extend(["--md", str(summary_path)])
        if sarif_path is not None:
            pieces.extend(["--sarif", str(sarif_path)])
        if is_true(env("GITHUB_ANNOTATIONS", "true")):
            pieces.append("--github-annotations")
    elif command == "check":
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
        if is_true(env("GITHUB_ANNOTATIONS", "true")):
            pieces.append("--github-annotations")
    return pieces


def supplemental_commands(*, sarif_path: Path | None, summary_path: Path) -> list[list[str]]:
    command = env("COMMAND", "check").strip() or "check"
    if command != "rl-gate" or sarif_path is None:
        return []
    markdown = _base_command() + ["--format", "markdown", "--out", str(summary_path)]
    return [markdown]


def _find_pr_comment_id(api_base: str, repo: str, pr_number: int, headers: dict[str, str], marker: str) -> int | None:
    page = 1
    while page <= 20:
        list_url = f"{api_base}/repos/{repo}/issues/{pr_number}/comments?per_page=100&page={page}"
        request = Request(list_url, headers=headers, method="GET")
        with urlopen(request) as response:
            comments = json.loads(response.read().decode("utf-8"))
        if not isinstance(comments, list):
            break
        for comment in comments:
            if isinstance(comment, dict) and marker in str(comment.get("body") or ""):
                comment_id = comment.get("id")
                if isinstance(comment_id, int):
                    return comment_id
        if len(comments) < 100:
            break
        page += 1
    return None


def post_pr_summary_comment(summary_path: Path) -> bool:
    if not is_true(env("GITHUB_ANNOTATIONS", "true")):
        return True
    event_name = env("GITHUB_EVENT_NAME", "")
    event_path = env("GITHUB_EVENT_PATH", "")
    token = env("GH_TOKEN", "") or env("GITHUB_TOKEN", "")
    if event_name != "pull_request" or not event_path or not token or not summary_path.is_file():
        return True
    try:
        event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return True
    pr = event.get("pull_request") or {}
    pr_number = pr.get("number")
    if not pr_number:
        return True
    body = f"{COMMENT_MARKER}\n{summary_path.read_text(encoding='utf-8')}"
    api = env("GITHUB_API_URL", "https://api.github.com")
    repo = env("GITHUB_REPOSITORY", "")
    base = f"{api}/repos/{repo}/issues/{pr_number}/comments"
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
    }
    try:
        existing_id = _find_pr_comment_id(api, repo, int(pr_number), headers, COMMENT_MARKER)
        if existing_id is not None:
            update_url = f"{api}/repos/{repo}/issues/comments/{existing_id}"
            request = Request(
                update_url,
                data=json.dumps({"body": body}).encode(),
                headers=headers,
                method="PATCH",
            )
        else:
            request = Request(base, data=json.dumps({"body": body}).encode(), headers=headers, method="POST")
        with urlopen(request):
            return True
    except HTTPError as error:
        if error.code == 403:
            fork = bool(pr.get("head", {}).get("repo", {}).get("fork", False))
            hint = "a fork PR" if fork else "this pull request"
            print(
                f"Could not post honestenv summary comment (token may be read-only for {hint}).",
                flush=True,
            )
            return True
        raise


def main() -> int:
    summary_path = workdir() / "honestenv-summary.md"
    sarif_value = env("SARIF_FILE", "").strip()
    sarif_path = Path(sarif_value) if sarif_value else None
    if sarif_path is not None:
        sarif_path.parent.mkdir(parents=True, exist_ok=True)
    install_honestenv()
    commands = [build_command(sarif_path=sarif_path, summary_path=summary_path)]
    commands.extend(supplemental_commands(sarif_path=sarif_path, summary_path=summary_path))
    exit_code = 0
    for cmd in commands:
        completed = subprocess.run(cmd, check=False)
        exit_code = max(exit_code, int(completed.returncode))
    if summary_path.is_file():
        append_step_summary(summary_path)
    try:
        post_pr_summary_comment(summary_path)
    except HTTPError as error:
        if error.code != 403:
            exit_code = max(exit_code, 1)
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