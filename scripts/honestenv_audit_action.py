#!/usr/bin/env python3
"""Run honestenv audit from the composite GitHub Action."""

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
COMMENT_MARKER = "<!-- honestenv-audit-summary -->"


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


def pull_request_base_ref() -> str | None:
    if env("GITHUB_EVENT_NAME", "") != "pull_request":
        return None
    event_path = env("GITHUB_EVENT_PATH", "")
    if not event_path:
        return None
    try:
        event = json.loads(Path(event_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    pr = event.get("pull_request")
    if not isinstance(pr, dict):
        return None
    base = pr.get("base")
    if isinstance(base, dict):
        sha = base.get("sha")
        if isinstance(sha, str) and sha.strip():
            return sha.strip()
        ref = base.get("ref")
        if isinstance(ref, str) and ref.strip():
            return ref.strip()
    return None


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
    if not is_true(env("COMMENT_PR", "false")):
        return True
    event_path = env("GITHUB_EVENT_PATH", "")
    token = env("GH_TOKEN", "") or env("GITHUB_TOKEN", "")
    if env("GITHUB_EVENT_NAME", "") != "pull_request" or not event_path or not token or not summary_path.is_file():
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
            print(
                "Could not post honestenv audit PR comment (token may be read-only for this pull request).",
                flush=True,
            )
            return True
        raise


def build_command(
    out_path: Path,
    summary_path: Path,
    evidence_dir: str,
    *,
    changed_since: str | None,
) -> list[str]:
    profile = env("PROFILE", "audit")
    tier = env("TIER", "static")
    command = [
        "honestenv", "audit", env("TASK_PATH"),
        "--profile", profile,
        "--tier", tier,
        "--out", str(out_path),
        "--summary-md", str(summary_path),
    ]
    if changed_since:
        command.extend(["--changed-since", changed_since])
    if profile == "audit" and tier in ("docker", "full"):
        command.extend(["--runtime-network", env("RUNTIME_NETWORK", "auto")])
    if is_true(env("GITHUB_ANNOTATIONS", "true")):
        command.append("--github-annotations")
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


def write_clean_skip_summary(summary_path: Path) -> None:
    summary_path.write_text(
        "# honestenv audit\n\n"
        "No task directories changed under the configured `task-path` for this pull request.\n\n"
        "Overall verdict: `clean`\n",
        encoding="utf-8",
    )


def skip_changed_only(summary_path: Path, out_path: Path) -> int:
    write_clean_skip_summary(summary_path)
    state = {
        "complete": True,
        "verdicts": {},
        "results": {},
        "identity": {"check_profile": env("PROFILE", "audit"), "tier": env("TIER", "static")},
    }
    out_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    append_step_summary(summary_path)
    write_github_output({
        "verdict": "clean",
        "summary-path": str(summary_path),
        "evidence-dir": env("EVIDENCE_DIR").strip(),
    })
    return 0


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

    changed_since = None
    if is_true(env("CHANGED_ONLY", "false")):
        changed_since = pull_request_base_ref()
        if changed_since:
            try:
                from honestenv.reporting.git_tasks import changed_task_dirs

                if not changed_task_dirs(Path(env("TASK_PATH")), changed_since):
                    code = skip_changed_only(summary_path, out_path)
                    try:
                        post_pr_summary_comment(summary_path)
                    except HTTPError as error:
                        if error.code != 403:
                            code = max(code, 1)
                    return code
            except ValueError as error:
                print(f"honestenv action: changed-only skipped: {error}", flush=True)

    completed = subprocess.run(
        build_command(out_path, summary_path, evidence_dir, changed_since=changed_since),
        check=False,
    )
    code = completed.returncode

    if not summary_path.is_file():
        summary_path.write_text(
            "# honestenv audit\n\n"
            f"Audit exited with code {code} before a summary was written.\n\n"
            "Overall verdict: `error`\n",
            encoding="utf-8",
        )
    append_step_summary(summary_path)
    try:
        post_pr_summary_comment(summary_path)
    except HTTPError as error:
        if error.code == 403:
            print(
                "Could not post honestenv audit PR comment (token may be read-only for this pull request).",
                flush=True,
            )
        else:
            code = max(code, 1)
    verdict = overall_verdict(out_path, code)
    write_github_output({
        "verdict": verdict,
        "summary-path": str(summary_path),
        "evidence-dir": evidence_dir,
    })
    if is_true(env("ADVISORY", "false")) and code in (0, 1):
        return 0
    return code


if __name__ == "__main__":
    sys.exit(main())