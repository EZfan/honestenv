import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .types import CommandResult


def harbor_executable() -> str:
    """Locate the harbor CLI: PATH first, then beside the running interpreter.

    The sibling lookup covers installs where only the honestenv script is
    exposed on PATH (for example `uv tool install honestenv`, which does not
    expose dependency executables) and invocations by absolute path without
    activating the virtual environment.
    """
    if shutil.which("harbor"):
        return "harbor"
    sibling = Path(sys.executable).parent / "harbor"
    if sibling.is_file():
        return str(sibling)
    return "harbor"


_LINT_CACHE: dict[tuple[str, str, bool], CommandResult] = {}


def clear_lint_cache() -> None:
    _LINT_CACHE.clear()


def _lint_input_digest(root: Path) -> str:
    """Digest of task files that affect `harbor lint`; excludes reward scripts under tests/."""
    hasher = hashlib.sha256()
    candidates: list[Path] = []
    for name in ("task.toml", "instruction.md", "dataset.toml"):
        path = root / name
        if path.is_file():
            candidates.append(path)
    environment = root / "environment"
    if environment.is_dir():
        for path in sorted(environment.rglob("*")):
            if path.is_file() and not path.is_symlink():
                candidates.append(path)
    for name in ("tests/Dockerfile", "tests/docker-compose.yaml"):
        path = root / name
        if path.is_file():
            candidates.append(path)
    candidates.extend(sorted(root.glob("steps/*/tests/docker-compose.yaml")))
    for path in sorted(candidates, key=lambda item: str(item.relative_to(root))):
        hasher.update(str(path.relative_to(root)).encode("utf-8"))
        hasher.update(b"\0")
        hasher.update(path.read_bytes())
        hasher.update(b"\0")
    return hasher.hexdigest()


HARBOR_MISSING = (
    "harbor executable not found on PATH; honestenv needs Harbor for lint and "
    "runtime checks. Install it with `pip install honestenv` (which pulls in "
    "harbor>=0.27.0,<1.0) in the same environment, make sure that environment's "
    "bin directory is on PATH, then retry."
)


def _run_harbor(argv: list[str], **options) -> CommandResult | None:
    """Run a harbor command; return None when the executable is missing."""
    try:
        result = subprocess.run(argv, capture_output=True, text=True, check=False, **options)
    except FileNotFoundError:
        return None
    return CommandResult(
        argv=argv,
        returncode=result.returncode,
        stdout=result.stdout,
        stderr=result.stderr,
    )


def lint(task_dir: Path, *, extend_select_all: bool = True, timeout: float | None = None) -> CommandResult:
    root = Path(task_dir).resolve()
    digest = _lint_input_digest(root)
    cache_key = (str(root), digest, extend_select_all)
    cached = _LINT_CACHE.get(cache_key)
    if cached is not None:
        return cached

    argv = [harbor_executable(), "lint"]
    if extend_select_all:
        argv.extend(["--extend-select", "ALL"])
    argv.append(str(task_dir))

    options = {} if timeout is None else {"timeout": timeout}
    command = _run_harbor(argv, **options)
    if command is None:
        # Do not cache: installing Harbor should take effect on the next call.
        return CommandResult(argv=argv, returncode=127, stdout="", stderr=HARBOR_MISSING)
    _LINT_CACHE[cache_key] = command
    return command


def read_reward(jobs_dir: Path) -> float | int | None:
    # Harbor 0.27.0 persists individual trial results separately from job summaries.
    result_paths = list(jobs_dir.glob("*/*/result.json"))
    if len(result_paths) != 1:
        return None
    try:
        result = json.loads(result_paths[0].read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(result, dict) or result.get("reward_valid") is not True:
        return None
    verifier = result.get("verifier_result")
    rewards = verifier.get("rewards") if isinstance(verifier, dict) else None
    reward = rewards.get("reward") if isinstance(rewards, dict) else None
    if type(reward) is int or (type(reward) is float and math.isfinite(reward)):
        return reward
    return None


def run(task_dir: Path, *, agent: str) -> CommandResult:
    with tempfile.TemporaryDirectory(prefix="honestenv-jobs-") as directory:
        argv = [
            harbor_executable(), "run", "-p", str(task_dir), "-a", agent, "-e", "docker",
            "--jobs-dir", directory, "--yes",
        ]
        command = _run_harbor(argv)
        if command is None:
            return CommandResult(argv=argv, returncode=127, stdout="", stderr=HARBOR_MISSING)
        command.reward = read_reward(Path(directory))
        return command