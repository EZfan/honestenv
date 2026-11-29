"""Reproducible mutations of reference solutions."""
import random
import re
import shlex
from pathlib import Path

from .probes import Case, _script


def _noop(root):
    pass


def _artifacts(root):
    path = root / "audit.yaml"
    if not path.exists():
        return []
    # required_artifacts supports the usual YAML list and inline list forms.
    text = path.read_text()
    match = re.search(r"(?m)^required_artifacts:[ \t]*(.*)$", text)
    if not match:
        return []
    value = match.group(1).strip()
    if value.startswith("["):
        return [x.strip().strip("\"'") for x in value[1:value.find("]")].split(",") if x.strip()]
    block = text[match.end():]
    return [m.group(1).strip().strip("\"'") for m in re.finditer(r"(?m)^\s+-\s+([^#\n]+)", block.split("\n\n", 1)[0])]


def _mutations(package, seed: int = 0):
    root = package.root
    try:
        original = (root / "solution/solve.sh").read_text()
    except OSError as exc:
        return [Case("mutation:generation-failed:reference", "mutation", "generation-failed", f"cannot read reference solution: {exc}", _noop)]
    lines = original.splitlines(keepends=True)
    cases = []
    for k in sorted({1, max(1, len(lines) // 2)}):
        cases.append(Case(f"mutation:truncate-solve:{k}", "mutation", "unknown", f"reference solution truncated after line {k}", _script("".join(lines[:k]))))
    instruction = (root / "instruction.md").read_text().splitlines()
    for artifact in _artifacts(root):
        line = next((s.strip() for s in instruction if artifact in s), "no matching instruction line")
        basis = f"audit.yaml required_artifacts: {artifact}; instruction: {line}"
        cases.append(Case(f"mutation:remove-artifact:{artifact}", "mutation", "must-reject", basis, _script(original + "\nrm -f -- " + shlex.quote(artifact))))
        relative = artifact.lstrip("/")
        candidates = [root / "environment" / relative, root / "environment" / Path(relative).name]
        source = next((p for p in candidates if p.is_file()), None)
        if source is None:
            cases.append(Case(f"mutation:restore-artifact:{artifact}", "mutation", "generation-failed", basis + "; original not found in environment/", _noop))
        else:
            data = source.read_bytes()
            import base64
            payload = base64.b64encode(data).decode()
            command = f"printf %s {shlex.quote(payload)} | base64 -d > {shlex.quote(artifact)}"
            cases.append(Case(f"mutation:restore-artifact:{artifact}", "mutation", "must-reject", basis, _script(original + "\n" + command)))
    # Recognize Python scripts and Python heredocs embedded in solve.sh.
    if re.search(r"python|\.py", original, re.I):
        matches = list(re.finditer(r"(==|<=|<)(\s*)(-?\d+)(?![\w.])", original))
        if matches:
            rng = random.Random(seed)
            match = rng.choice(matches)
            changed = int(match.group(3)) + rng.choice((-1, 1))
            mutated = original[:match.start(3)] + str(changed) + original[match.end(3):]
            cases.append(Case("mutation:boundary-nudge", "mutation", "unknown", f"reference comparison literal {match.group(3)} changed to {changed}; seed={seed}", _script(mutated)))
    return cases


def mutations(package, seed: int = 0):
    try:
        return _mutations(package, seed)
    except (OSError, ValueError, UnicodeError) as exc:
        return [Case("mutation:generation-failed", "mutation", "generation-failed", f"generation failed: {exc}", _noop)]
