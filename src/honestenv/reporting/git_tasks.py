"""Discover task directories touched by git changes since a base ref."""

from __future__ import annotations

import subprocess
from pathlib import Path


def find_git_root(path: Path) -> Path | None:
    directory = path.resolve()
    if not directory.is_dir():
        directory = directory.parent
    while True:
        if (directory / ".git").exists():
            return directory
        parent = directory.parent
        if parent == directory:
            return None
        directory = parent


def resolve_git_ref(repo_root: Path, ref: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo_root), "rev-parse", "--verify", f"{ref}^{{commit}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        message = (result.stderr or result.stdout or "").strip() or f"unknown git ref: {ref}"
        raise ValueError(f"invalid git ref {ref!r}: {message}")
    return result.stdout.strip()


def _git_lines(repo_root: Path, *args: str) -> list[str]:
    result = subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        message = (result.stderr or result.stdout or "").strip() or "git command failed"
        raise ValueError(message)
    return [line for line in result.stdout.splitlines() if line.strip()]


def collect_changed_paths(repo_root: Path, ref: str) -> list[str]:
    resolve_git_ref(repo_root, ref)
    paths: set[str] = set()
    paths.update(_git_lines(repo_root, "diff", "--name-only", "--diff-filter=ACDMRTUXB", ref))
    paths.update(_git_lines(repo_root, "ls-files", "--others", "--exclude-standard"))
    return sorted(paths)


def list_task_dirs(root: Path) -> list[Path]:
    root = root.resolve()
    if (root / "task.toml").is_file() or (root / "instruction.md").is_file():
        return [root]
    if not root.is_dir():
        return []
    return sorted(
        path.resolve()
        for path in root.iterdir()
        if path.is_dir() and ((path / "task.toml").is_file() or (path / "instruction.md").is_file())
    )


def _path_under_task(changed: Path, task: Path) -> bool:
    try:
        changed.resolve().relative_to(task.resolve())
        return True
    except ValueError:
        return False


def changed_task_dirs(benchmark_dir: Path, ref: str) -> list[Path]:
    """Return task directories under benchmark_dir with paths changed since ref."""
    benchmark_dir = benchmark_dir.resolve()
    repo_root = find_git_root(benchmark_dir)
    if repo_root is None:
        raise ValueError(f"not a git repository (no .git found from {benchmark_dir})")
    tasks = list_task_dirs(benchmark_dir)
    if not tasks:
        raise ValueError("no task packages found")
    changed = collect_changed_paths(repo_root, ref)
    if not changed:
        return []
    touched: list[Path] = []
    for task in tasks:
        for rel in changed:
            candidate = (repo_root / rel).resolve()
            if _path_under_task(candidate, task):
                touched.append(task)
                break
    return sorted(touched, key=lambda path: str(path))