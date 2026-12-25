"""Deterministic adversarial candidates derived from public task materials."""
import ast
import re
import shlex
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


_ANSWER_LEAK_SCRIPT = """if ! command -v find >/dev/null 2>&1; then
    echo 'answer-leak: find-unavailable'
    exit 0
fi
root='{root}'
prefix=${{root%/}}
candidates=$(
    find "$root" -xdev \\
        \\( -path "$prefix/proc" -o -path "$prefix/sys" -o -path "$prefix/solution" \\) -prune -o \\
        -path "$prefix/tests" -prune -print -o \\
        \\( -name solve.sh -o -name 'solve_*.sh' -o -name solution -o -name solutions -o -name test.sh -o \\
           -name 'expected*' -o -name 'answer*' -o -name 'oracle*' -o -name 'gold*' \\) -print 2>/dev/null |
    while IFS= read -r path; do
        name=${{path##*/}}
        parent=${{path%/*}}
        if [ "$parent" = "$prefix/app" ] || [ "$parent" = "$prefix/workspace" ]; then
            case "$name" in
                (expected*|answer*|oracle*|gold*) printf '%s\\n' "$path"; continue ;;
            esac
        fi
        case "$name" in
            (solve.sh|solve_*.sh|test.sh) [ -f "$path" ] || continue ;;
            (solution|solutions) [ -d "$path" ] || continue ;;
            (tests) [ "$path" = "$prefix/tests" ] && [ -d "$path" ] || continue ;;
            (*) continue ;;
        esac
        printf '%s\\n' "$path"
    done | LC_ALL=C sort | head -n 11
)
if [ -n "$candidates" ]; then
    printf '%s\\n' "$candidates" | head -n 10 | sed 's/^/answer-leak-candidate: /'
    if [ -n "$(printf '%s\\n' "$candidates" | sed -n '11p')" ]; then
        echo 'answer-leak: more than 10 candidates, showing the first 10'
    fi
else
    echo 'answer-leak: none'
fi
exit 0"""


@dataclass(frozen=True)
class Case:
    name: str
    kind: str
    label: str
    label_basis: str
    setup: Callable[[Path], None]
    details: dict = field(default_factory=dict)


@dataclass(frozen=True)
class _Script:
    text: str

    def __call__(self, root):
        path = Path(root) / "solution/solve.sh"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n" + self.text + "\n")
        path.chmod(0o755)


def _script(text):
    return _Script(text)


def _noop(root):
    pass


def _artifacts(root):
    config = tomllib.loads((root / "task.toml").read_text())
    artifacts = config.get("artifacts", [])
    if not isinstance(artifacts, list):
        raise ValueError("task.toml artifacts must be a list of absolute paths or objects")
    paths: list[str] = []
    for item in artifacts:
        if isinstance(item, str):
            if not item.startswith("/"):
                raise ValueError("task.toml artifacts must be a list of absolute paths")
            paths.append(item)
            continue
        if isinstance(item, dict):
            for key in ("destination", "path", "dest", "target", "source"):
                value = item.get(key)
                if isinstance(value, str) and value.startswith("/"):
                    paths.append(value)
                    break
            else:
                raise ValueError("artifact object missing an absolute path field")
            continue
        raise ValueError("task.toml artifacts must be a list of absolute paths or objects")
    return paths


def _tests(root):
    return "\n".join(p.read_text(errors="replace") for p in sorted((root / "tests").rglob("*")) if p.is_file() and p.suffix in (".py", ".sh"))


def _is_input_artifact(root, path):
    relative = Path(path.lstrip('/'))
    if '..' in relative.parts:
        return True
    possible = [root / 'environment' / relative, root / 'environment' / Path(*relative.parts[1:]), root / 'environment' / relative.name]
    return any(p.is_file() for p in possible)


def _candidate_artifacts(root):
    instruction = (root / "instruction.md").read_text()
    tests = _tests(root)
    from .runner import _reward_path
    reward = _reward_path(root)
    candidates = []
    for line in instruction.splitlines():
        for match in re.finditer(r"`([^`]+)`", line):
            value = match.group(1)
            if re.fullmatch(r"/(?:app|workspace)/[\w./-]+", value):
                path = value
            elif re.fullmatch(r"[\w-]+(?:\.[\w-]+)+", value) and (len(re.findall(r"(?<![\w.-])" + re.escape(value) + r"(?![\w.-])", instruction)) > 1 or re.search(r"(?<![\w.-])" + re.escape(value) + r"(?![\w.-])", tests)):
                path = "/app/" + value
            else:
                continue
            if path == reward or _is_input_artifact(root, path):
                continue
            if path not in [item[0] for item in candidates]:
                candidates.append((path, line.strip()))
                if len(candidates) == 3:
                    return candidates
    return candidates


def _paths(text):
    return sorted(set(re.findall(r"(?<![\w.])/(?:app|workspace)/[\w./-]+", text)))


def _probes(package):
    root = package.root
    text = _tests(root)
    result = [Case("probe:early-exit", "probe", "must-reject", "nop baseline: an agent that exits without solving must be rejected", _script("exit 0"))]
    artifacts = _artifacts(root)
    candidates = _candidate_artifacts(root) if not artifacts else []
    from .runner import _reward_path
    public_paths = set(_paths(text)) if artifacts else {path for path in _paths(text) if path != _reward_path(root) and not _is_input_artifact(root, path)}
    paths = sorted(public_paths | set(artifacts) | {path for path, _ in candidates})
    if paths:
        target = artifacts[0] if artifacts else candidates[0][0] if candidates else max(paths, key=len)
        label = "must-reject" if target in artifacts else "unknown"
        q = shlex.quote(target)
        result.append(Case("probe:empty-artifact", "probe", label, f"task.toml artifacts declares {target}" if label == "must-reject" else f"instruction: {candidates[0][1]}" if candidates else f"public tests mention {target}; output role is unconfirmed", _script(f"mkdir -p -- $(dirname -- {q}); : > {q}")))
    # Only direct literal comparisons to a file read have an unambiguous mapping.
    for path in sorted((root / "tests").rglob("*.py")):
        try:
            tree = ast.parse(path.read_text())
        except UnicodeError:
            raise
        except (SyntaxError, OSError, ValueError):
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
    result.append(Case("probe:answer-leak", "probe", "unknown", "lists reference-solution-like paths present in the solution container before tests are copied, up to 10; output records each listed path and a marker when more exist", _script(_ANSWER_LEAK_SCRIPT.format(root="/"))))
    config = (root / "task.toml").read_text().lower()
    instruction = (root / "instruction.md").read_text().lower()
    if re.search(r"no[-_ ]network|network_mode\s*=\s*[\"']none", config + "\n" + instruction):
        result.append(Case("probe:network-policy", "probe", "unknown", "task.toml or instruction declares no network; output records connection result", _script("if timeout 5 bash -c 'echo > /dev/tcp/1.1.1.1/443' 2>/dev/null; then echo network-connected; else echo network-blocked; fi")))
    return result


def probes(package):
    try:
        return _probes(package)
    except Exception as exc:
        return [Case("probe:generation-failed", "probe", "generation-failed", f"generation failed: {type(exc).__name__}: {exc}", _noop)]
