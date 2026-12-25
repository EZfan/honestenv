"""Static false-negative checks for verifier scripts (artifact visibility, early exit, offline use)."""

from __future__ import annotations

import ast
import re
import tomllib
from pathlib import Path

from ..types import GateReport, TaskPackage

_PUBLIC_FETCH = re.compile(
    r"(?i)\b(?:curl|wget|fetch|httpie)\b|\bgit\s+clone\s+(?:https?|git@)",
)
_PIP_ONLINE = re.compile(r"(?i)\bpip(?:3)?\s+install\b(?![^\n#]*--require-hashes)")
_EARLY_EXIT_ZERO = re.compile(r"(?m)^\s*exit\s+0\b|^\s*return\s+0\b")
_PYTEST = re.compile(r"(?i)\bpytest\b")
_IGNORE_PYTEST_RC = re.compile(r"(?i)pytest[^;\n]*(?:\|\||;)\s*(?:true|exit\s+0)")
_GIT_DIFF = re.compile(r"(?m)\bgit\s+diff\b(?!\s+--cached)")
_HARD_PATH = re.compile(r"""(/[\w./-]+\.(?:txt|json|csv|sqlite|py|sh|md|yaml|yml|toml))""")


def _read_script(root: Path) -> str:
    path = root / "tests" / "test.sh"
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _artifacts(config: dict) -> list[str]:
    items = config.get("artifacts")
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, str) and item.strip()]


def _gitignore_hides_artifacts(root: Path, artifacts: list[str]) -> list[str]:
    gitignore = root / ".gitignore"
    if not gitignore.is_file() or not artifacts:
        return []
    try:
        patterns = [
            line.strip()
            for line in gitignore.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
    except OSError:
        return []
    hidden: list[str] = []
    for artifact in artifacts:
        name = Path(artifact).name
        for pattern in patterns:
            if pattern == name or pattern.endswith(f"/{name}") or (
                "*" in pattern and name.endswith(pattern.lstrip("*"))
            ):
                hidden.append(f"verifier-fn: .gitignore pattern `{pattern}` may hide artifact {artifact}")
    return hidden


def _artifact_path_findings(root: Path, script: str, artifacts: list[str]) -> list[str]:
    findings: list[str] = []
    if artifacts and _GIT_DIFF.search(script) and "git add" not in script and "git status" not in script:
        findings.append(
            "verifier-fn: `git diff` without staging untracked outputs can miss undeclared artifacts"
        )
    referenced = {match.group(1) for match in _HARD_PATH.finditer(script)}
    tests_dir = root / "tests"
    py_paths: set[str] = set()
    if tests_dir.is_dir():
        for path in tests_dir.rglob("*.py"):
            try:
                tree = ast.parse(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, SyntaxError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("/"):
                    if "/" in node.value:
                        py_paths.add(node.value)
    checked = referenced | py_paths
    for artifact in artifacts:
        if not any(artifact == path or artifact.endswith(path) or path.endswith(artifact) for path in checked):
            if artifact not in script:
                findings.append(
                    f"verifier-fn: packaged artifact {artifact} not referenced in verifier scripts"
                )
    only_outputs = sorted(path for path in checked if path.startswith("/app/") or path.startswith("/workspace/"))
    if len(only_outputs) == 1 and len(artifacts) > 1:
        findings.append(
            f"verifier-fn: verifier appears to check only {only_outputs[0]} while task.toml lists more artifacts"
        )
    findings.extend(_gitignore_hides_artifacts(root, artifacts))
    return list(dict.fromkeys(findings))


def _early_exit_findings(script: str) -> list[str]:
    findings: list[str] = []
    if not script.strip():
        return findings
    lines = script.splitlines()
    pytest_line = next((index for index, line in enumerate(lines) if _PYTEST.search(line)), None)
    if pytest_line is not None:
        prefix = "\n".join(lines[:pytest_line])
        if _EARLY_EXIT_ZERO.search(prefix):
            findings.append("verifier-fn: unconditional `exit 0` appears before pytest in test.sh")
        body = "\n".join(lines[pytest_line:])
        if _IGNORE_PYTEST_RC.search(body):
            findings.append("verifier-fn: pytest exit status is ignored via `|| true` or trailing `exit 0`")
        elif re.search(r"(?i)pytest[^;\n]*;\s*echo[^>\n]*>\s*/logs/verifier/reward", body) and not re.search(
            r"(?i)(?:if\s+pytest|\$\?|case\s+\$\?)", script
        ):
            findings.append(
                "verifier-fn: pytest run is not tied to reward write (missing exit-status guard)"
            )
    if re.search(r"(?m)^\s*echo\s+[^|]*>\s*/logs/verifier/reward", script) and _EARLY_EXIT_ZERO.search(script):
        findings.append("verifier-fn: reward may be written while an early `exit 0` bypasses test failures")
    return list(dict.fromkeys(findings))


def _offline_findings(root: Path, script: str) -> list[str]:
    findings: list[str] = []
    tests = root / "tests"
    sources: list[tuple[str, str]] = [("tests/test.sh", script)]
    if tests.is_dir():
        for path in sorted(tests.rglob("*.py")):
            try:
                sources.append((str(path.relative_to(root)), path.read_text(encoding="utf-8")))
            except OSError:
                continue
    for label, text in sources:
        for number, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            if _PUBLIC_FETCH.search(line):
                findings.append(
                    f"verifier-fn: {label}:{number}: verifier stage fetches remote resources (offline false-negative risk)"
                )
            if _PIP_ONLINE.search(line) and "--no-index" not in line and " PIP_NO_INDEX" not in line:
                findings.append(
                    f"verifier-fn: {label}:{number}: pip install without offline constraints in verifier tests"
                )
    return list(dict.fromkeys(findings))


def analyze_verifier_false_negative(root: Path) -> tuple[list[str], list[str]]:
    try:
        with (root / "task.toml").open("rb") as stream:
            config = tomllib.load(stream)
    except (OSError, ValueError, tomllib.TOMLDecodeError):
        return ["verifier-fn: cannot parse task.toml"], []
    script = _read_script(root)
    artifacts = _artifacts(config)
    errors: list[str] = []
    warnings: list[str] = []
    for item in _artifact_path_findings(root, script, artifacts):
        warnings.append(item)
    for item in _early_exit_findings(script):
        errors.append(item)
    for item in _offline_findings(root, script):
        errors.append(item)
    return list(dict.fromkeys(errors)), list(dict.fromkeys(warnings))


def check_verifier_false_negative(package: TaskPackage, *, profile: str = "factory") -> GateReport:
    errors, warnings = analyze_verifier_false_negative(package.root)
    if profile == "audit":
        demoted = [
            item
            for item in errors
            if any(
                token in item
                for token in (
                    "artifact",
                    "git diff",
                    ".gitignore",
                    "pip install",
                    "fetches remote",
                    "pytest exit status",
                    "pytest invoked without checking",
                )
            )
        ]
        errors = [item for item in errors if item not in demoted]
        warnings = list(dict.fromkeys(warnings + demoted))
    details = [f"integrity: {item}" for item in errors]
    details.extend(f"warning: {item}" for item in warnings)
    message = "; ".join(details) or "Verifier false-negative checks passed"
    return GateReport("verifier-fn", not errors, message)