"""Static reward path and reward.json key contract checks for verifier scripts."""

from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path

from ..types import GateReport, TaskPackage

_VERIFIER_REWARD_DIR = "/logs/verifier/"
_SHELL_WRITE = re.compile(
    r"""(?:^|[|&;]\s*|\s)(?:echo|printf)\s+[^|;&]*>\s*"""
    r"""(/[\w./-]*reward(?:\.txt|\.json)?)"""
    r"""|>\s*(/[\w./-]*reward(?:\.txt|\.json)?)""",
    re.IGNORECASE,
)
_AGENT_WRITABLE = ("/app/", "/workspace/", "/tmp/")


def _explicit_reward_path(root: Path) -> str | None:
    try:
        with (root / "task.toml").open("rb") as stream:
            config = tomllib.load(stream)
    except (OSError, ValueError, tomllib.TOMLDecodeError):
        return None
    verifier = config.get("verifier")
    if not isinstance(verifier, dict):
        return None
    for key in ("reward_path", "reward_file"):
        value = verifier.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _collect_shell_reward_writes(script: str) -> set[str]:
    targets: set[str] = set()
    for line in script.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "reward" not in line.lower():
            continue
        for match in _SHELL_WRITE.finditer(line):
            path = next((group for group in match.groups() if group), None)
            if path:
                targets.add(path)
    return targets


def _collect_python_reward_writes(path: Path) -> tuple[set[str], set[str]]:
    targets: set[str] = set()
    json_keys: set[str] = set()
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except (OSError, UnicodeError, SyntaxError):
        return targets, json_keys
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            path_arg = None
            if isinstance(node.func, ast.Attribute) and node.func.attr in ("write", "write_text"):
                if node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    path_arg = node.args[0].value
            elif isinstance(node.func, ast.Name) and node.func.id == "open" and node.args:
                if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    path_arg = node.args[0].value
            if path_arg and "reward" in path_arg and path_arg.endswith((".txt", ".json")):
                targets.add(path_arg)
            if isinstance(node.func, ast.Attribute) and node.func.attr == "dump" and node.args:
                if isinstance(node.args[0], ast.Dict):
                    for key in node.args[0].keys:
                        if isinstance(key, ast.Constant) and isinstance(key.value, str):
                            json_keys.add(key.value)
    return targets, json_keys


def analyze_reward_contract(root: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    declared = _explicit_reward_path(root)
    test_sh = root / "tests" / "test.sh"
    shell_targets: set[str] = set()
    if test_sh.is_file():
        try:
            shell_targets = _collect_shell_reward_writes(test_sh.read_text(encoding="utf-8"))
        except OSError:
            errors.append("reward-contract: cannot read tests/test.sh")
    py_targets: set[str] = set()
    json_key_sets: list[set[str]] = []
    tests_dir = root / "tests"
    if tests_dir.is_dir():
        for path in sorted(tests_dir.rglob("*.py")):
            targets, keys = _collect_python_reward_writes(path)
            py_targets |= targets
            if keys:
                json_key_sets.append(keys)
    write_targets = {path for path in (shell_targets | py_targets) if path.endswith((".txt", ".json"))}
    if declared and write_targets and declared not in write_targets:
        if Path(declared).name != Path(next(iter(write_targets))).name:
            warnings.append(
                f"reward-contract: verifier writes {', '.join(sorted(write_targets))} "
                f"but task.toml declares reward_path {declared}"
            )
    txt_writes = {path for path in write_targets if path.endswith(".txt")}
    json_writes = {path for path in write_targets if path.endswith(".json")}
    if len(txt_writes) > 1 or len(json_writes) > 1:
        warnings.append(
            "reward-contract: verifier writes multiple distinct reward files: "
            + ", ".join(sorted(write_targets))
        )
    if txt_writes and json_writes:
        keys_union = set().union(*json_key_sets) if json_key_sets else set()
        if keys_union and "reward" not in keys_union:
            warnings.append(
                "reward-contract: mixed reward.txt and reward.json writes without a 'reward' key in reward.json"
            )
    if len(json_key_sets) > 1:
        reference = json_key_sets[0]
        if any(keys != reference for keys in json_key_sets[1:]):
            warnings.append(
                "reward-contract: inconsistent reward.json key sets across verifier Python files"
            )
    for path in write_targets:
        if any(path.startswith(prefix) for prefix in _AGENT_WRITABLE):
            warnings.append(
                f"reward-contract: verifier writes reward to agent-writable path {path}; prefer {_VERIFIER_REWARD_DIR}"
            )
    if declared and declared.startswith(_AGENT_WRITABLE):
        errors.append(f"reward-contract: declared reward_path {declared} is agent-writable")
    return errors, warnings


def check_reward_contract(package: TaskPackage, *, profile: str = "factory") -> GateReport:
    errors, warnings = analyze_reward_contract(package.root)
    if profile == "audit":
        demoted = [item for item in errors if "agent-writable" in item]
        errors = [item for item in errors if item not in demoted]
        warnings = list(dict.fromkeys(warnings + demoted))
    details = [f"integrity: {item}" for item in dict.fromkeys(errors)]
    details.extend(f"warning: {item}" for item in dict.fromkeys(warnings))
    passed = not errors
    message = "; ".join(details) or "Reward contract checks passed"
    return GateReport("reward-contract", passed, message)