"""Static reward path and reward.json key contract checks for verifier scripts."""

from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path

from ..types import GateReport, TaskPackage

_REWARD_PATH = re.compile(
    r"""(?P<path>/[\w./-]*reward(?:\.txt|\.json)?|"""
    r"""/logs/verifier/reward(?:\.txt|\.json)?|\$\{?\w*reward\w*\}?)""",
    re.IGNORECASE,
)
_JSON_WRITE = re.compile(
    r"""json\.dump\s*\(\s*\{([^}]*)\}|"""
    r"""['"]reward['"]\s*:\s*|"""
    r"""\.write_text\s*\(\s*['\"]?\{[^'\"]*['\"]reward['\"]""",
    re.IGNORECASE,
)
_AGENT_WRITABLE = ("/app/", "/workspace/", "/tmp/")


def _declared_reward_path(root: Path) -> str | None:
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
    script = root / "tests" / "test.sh"
    if script.is_file():
        match = re.search(r"(/[\w./-]*reward(?:\.txt|\.json)?)", script.read_text(errors="replace"))
        if match:
            return match.group(1)
    return "/logs/verifier/reward.txt"


def _collect_shell_reward_targets(script: str) -> set[str]:
    targets: set[str] = set()
    for match in _REWARD_PATH.finditer(script):
        path = match.group("path")
        if path.startswith("$"):
            continue
        targets.add(path)
    return targets


def _collect_python_reward_info(path: Path) -> tuple[set[str], set[str]]:
    targets: set[str] = set()
    json_keys: set[str] = set()
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except (OSError, UnicodeError, SyntaxError):
        return targets, json_keys
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if "reward" in node.value and node.value.endswith((".txt", ".json")):
                targets.add(node.value)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in ("write", "write_text", "open") and node.args:
                arg0 = node.args[0]
                if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                    if "reward" in arg0.value:
                        targets.add(arg0.value)
        if isinstance(node, ast.Dict):
            for key in node.keys:
                if isinstance(key, ast.Constant) and isinstance(key.value, str):
                    json_keys.add(key.value)
    for match in re.finditer(r"""['"](\w+)['"]\s*:\s*""", source):
        if match.group(1) not in ("reward", "score"):
            continue
        json_keys.add(match.group(1))
    for match in re.finditer(r"""\[\s*['"](\w+)['"]\s*\]""", source):
        json_keys.add(match.group(1))
    return targets, json_keys


def analyze_reward_contract(root: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    declared = _declared_reward_path(root)
    test_sh = root / "tests" / "test.sh"
    shell_targets: set[str] = set()
    if test_sh.is_file():
        try:
            shell_targets = _collect_shell_reward_targets(test_sh.read_text(encoding="utf-8"))
        except OSError:
            errors.append("reward-contract: cannot read tests/test.sh")
    py_targets: set[str] = set()
    json_key_sets: list[set[str]] = []
    tests_dir = root / "tests"
    if tests_dir.is_dir():
        for path in sorted(tests_dir.rglob("*.py")):
            targets, keys = _collect_python_reward_info(path)
            py_targets |= targets
            if keys:
                json_key_sets.append(keys)
    all_targets = shell_targets | py_targets
    normalized = {path for path in all_targets if path.endswith((".txt", ".json"))}
    if declared and normalized:
        declared_name = Path(declared).name
        mismatched = [path for path in normalized if Path(path).name != declared_name and path != declared]
        if mismatched and declared not in normalized:
            warnings.append(
                "reward-contract: verifier writes "
                + ", ".join(sorted(mismatched))
                + f" but task declares reward path {declared}"
            )
    distinct_bases = {path.rsplit(".", 1)[0] for path in normalized if "." in path}
    if len(distinct_bases) > 1:
        warnings.append(
            "reward-contract: verifier writes multiple reward file families: "
            + ", ".join(sorted(normalized))
        )
    for path in normalized:
        if any(path.startswith(prefix) for prefix in _AGENT_WRITABLE):
            warnings.append(
                f"reward-contract: reward path {path} is agent-writable; prefer /logs/verifier/"
            )
    if len(json_key_sets) > 1:
        reference = json_key_sets[0]
        if any(keys != reference for keys in json_key_sets[1:]):
            warnings.append(
                "reward-contract: inconsistent reward.json key sets across verifier Python files: "
                + "; ".join(", ".join(sorted(keys)) for keys in json_key_sets)
            )
    reward_json = [path for path in normalized if path.endswith(".json")]
    reward_txt = [path for path in normalized if path.endswith(".txt")]
    if reward_json and reward_txt:
        keys_flat = set().union(*json_key_sets) if json_key_sets else set()
        if keys_flat and "reward" not in keys_flat:
            warnings.append(
                "reward-contract: mixed reward.txt and reward.json writes; reward.json keys lack 'reward'"
            )
    non_atomic = False
    if test_sh.is_file():
        text = test_sh.read_text(errors="replace")
        if re.search(r">\s*/(?:app|workspace)/[\w./-]*reward", text) and "logs/verifier" not in text:
            non_atomic = True
    if non_atomic:
        warnings.append(
            "reward-contract: reward may be written under an agent-writable path without using /logs/verifier"
        )
    if declared and declared.startswith(tuple(_AGENT_WRITABLE)):
        errors.append(f"reward-contract: declared reward_path {declared} is agent-writable")
    return errors, warnings


def check_reward_contract(package: TaskPackage, *, profile: str = "factory") -> GateReport:
    errors, warnings = analyze_reward_contract(package.root)
    details = [f"integrity: {item}" for item in dict.fromkeys(errors)]
    details.extend(f"warning: {item}" for item in dict.fromkeys(warnings))
    passed = not errors
    if profile == "audit" and not errors:
        passed = True
    message = "; ".join(details) or "Reward contract checks passed"
    return GateReport("reward-contract", passed, message)