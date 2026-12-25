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


def merge_base_with_head(repo_root: Path, ref: str) -> str:
    resolve_git_ref(repo_root, ref)
    lines = _git_lines(repo_root, "merge-base", "HEAD", ref)
    if not lines:
        raise ValueError(f"could not compute merge-base between HEAD and {ref!r}")
    return lines[0]


def _paths_from_name_status_output(stdout: str) -> set[str]:
    paths: set[str] = set()
    for line in stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        status = parts[0]
        if status and status[0] in ("R", "C") and len(parts) >= 3:
            paths.add(parts[1])
            paths.add(parts[2])
        else:
            paths.add(parts[-1])
    return paths


def _paths_from_diff_status(repo_root: Path, revision: str, *, cached: bool) -> set[str]:
    command = ["git", "-C", str(repo_root), "diff", "--name-status", "-M", revision]
    if cached:
        command.insert(-1, "--cached")
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        message = (result.stderr or result.stdout or "").strip() or "git diff failed"
        raise ValueError(message)
    return _paths_from_name_status_output(result.stdout)


def _paths_from_diff_range(repo_root: Path, revision_range: str) -> set[str]:
    result = subprocess.run(
        ["git", "-C", str(repo_root), "diff", "--name-status", "-M", revision_range],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        message = (result.stderr or result.stdout or "").strip() or "git diff failed"
        raise ValueError(message)
    return _paths_from_name_status_output(result.stdout)


def collect_changed_paths(repo_root: Path, ref: str) -> list[str]:
    """Paths changed on HEAD since merge-base(HEAD, ref), plus local edits and untracked files."""
    merge_base = merge_base_with_head(repo_root, ref)
    paths: set[str] = set()
    paths.update(_paths_from_diff_range(repo_root, f"{merge_base}..HEAD"))
    paths.update(_paths_from_diff_status(repo_root, "HEAD", cached=False))
    paths.update(_paths_from_diff_status(repo_root, "HEAD", cached=True))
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


def is_multi_task_benchmark(root: Path) -> bool:
    tasks = list_task_dirs(root)
    if len(tasks) > 1:
        return True
    return bool(tasks and tasks[0].resolve() != root.resolve())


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
    return sorted(set(touched), key=lambda path: str(path))