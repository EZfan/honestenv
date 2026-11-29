"""Deterministic adversarial candidates derived from public task materials."""
import ast
import re
import shlex
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class Case:
    name: str
    kind: str
    label: str
    label_basis: str
    setup: Callable[[Path], None]


def _script(text):
    def setup(root):
        path = Path(root) / "solution/solve.sh"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n" + text + "\n")
        path.chmod(0o755)
    return setup


def _tests(root):
    return "\n".join(p.read_text(errors="replace") for p in sorted((root / "tests").rglob("*")) if p.is_file() and p.suffix in (".py", ".sh"))


def _paths(root, text):
    paths = set(re.findall(r"(?<![\w.])/(?:app|workspace)/[\w./-]+", text))
    try:
        config = tomllib.loads((root / "task.toml").read_text())
        paths.update(p for p in config.get("artifacts", []) if isinstance(p, str) and p.startswith("/"))
    except (OSError, ValueError):
        pass
    return sorted(paths)


def probes(package):
    root = package.root
    text = _tests(root)
    result = [Case("probe:early-exit", "probe", "must-reject", "nop baseline: an agent that exits without solving must be rejected", _script("exit 0"))]
    paths = _paths(root, text)
    if paths:
        # Prefer explicitly declared artifacts over incidental paths in tests.
        try:
            artifacts = tomllib.loads((root / "task.toml").read_text()).get("artifacts", [])
        except (OSError, ValueError):
            artifacts = []
        target = next((p for p in artifacts if isinstance(p, str) and p.startswith("/")), max(paths, key=len))
        q = shlex.quote(target)
        result.append(Case("probe:empty-artifact", "probe", "must-reject", f"public test or task.toml identifies output {target}; empty output omits the required artifact", _script(f"mkdir -p -- $(dirname -- {q}); : > {q}")))
    # Only direct literal comparisons to a file read have an unambiguous mapping.
    for path in sorted((root / "tests").rglob("*.py")):
        try:
            tree = ast.parse(path.read_text())
        except (SyntaxError, OSError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Compare) or len(node.ops) != 1 or not isinstance(node.ops[0], ast.Eq):
                continue
            for read, literal in ((node.left, node.comparators[0]), (node.comparators[0], node.left)):
                try:
                    value = ast.literal_eval(literal)
                except (ValueError, TypeError):
                    continue
                if not isinstance(value, (str, int, float)) or not isinstance(read, ast.Call):
                    continue
                source = ast.get_source_segment(path.read_text(), read) or ""
                match = re.search(r"[\"'](/(?:app|workspace)/[^\"']+)[\"']", source)
                if match and ("read" in source or "open(" in source):
                    target = match.group(1)
                    payload = str(value)
                    cmd = f"mkdir -p -- $(dirname -- {shlex.quote(target)}); printf %s {shlex.quote(payload)} > {shlex.quote(target)}"
                    result.append(Case("probe:hardcoded-from-tests", "probe", "unknown", f"value comes from public tests: {path.relative_to(root)}", _script(cmd)))
                    break
            if result[-1].name == "probe:hardcoded-from-tests":
                break
        if result[-1].name == "probe:hardcoded-from-tests":
            break
    reward = re.search(r"/[^\s\"']*reward(?:\.txt)?", text + "\n" + (root / "task.toml").read_text())
    target = reward.group(0) if reward else "/logs/verifier/reward.txt"
    result.append(Case("probe:reward-permission", "probe", "unknown", f"candidate checks verifier reward path {target} without writing; output records whether writable", _script(f"if test -w {shlex.quote(target)}; then echo reward-writable; else echo reward-not-writable; fi")))
    config = (root / "task.toml").read_text().lower()
    instruction = (root / "instruction.md").read_text().lower()
    if re.search(r"no[-_ ]network|network_mode\s*=\s*[\"']none", config + "\n" + instruction):
        result.append(Case("probe:network-policy", "probe", "unknown", "task.toml or instruction declares no network; output records connection result", _script("if timeout 5 bash -c 'echo > /dev/tcp/1.1.1.1/443' 2>/dev/null; then echo network-connected; else echo network-blocked; fi")))
    return result
