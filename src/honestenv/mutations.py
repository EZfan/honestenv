"""Reproducible mutations of reference solutions."""
import random
import re
import shlex
from pathlib import Path

from .probes import Case, _artifacts, _candidate_artifacts, _script


def _noop(root):
    pass


def _mutations(package, seed: int = 0):
    root = package.root
    try:
        original = (root / "solution/solve.sh").read_bytes().decode("utf-8")
    except OSError as exc:
        return [Case("mutation:generation-failed:reference", "mutation", "generation-failed", f"cannot read reference solution: {exc}", _noop)]
    lines = original.splitlines(keepends=True)
    cases = []
    first_code = next((i for i, line in enumerate(lines, 1) if line.strip() and not line.lstrip().startswith("#")), None)
    for k in sorted({first_code, max(first_code, len(lines) // 2)}) if first_code else []:
        cases.append(Case(f"mutation:truncate-solve:{k}", "mutation", "unknown", f"reference solution truncated after line {k}", _script("".join(lines[:k]))))
    instruction = (root / "instruction.md").read_text().splitlines()
    declared = _artifacts(root)
    candidates = [(path, None) for path in declared] if declared else _candidate_artifacts(root)
    for artifact, candidate_line in candidates:
        line = next((s.strip() for s in instruction if artifact in s), next((s.strip() for s in instruction if s.strip()), "instruction is empty"))
        basis = f"task.toml artifacts: {artifact}; instruction: {line}" if declared else f"instruction: {candidate_line}"
        label = "must-reject" if declared else "unknown"
        cases.append(Case(f"mutation:remove-artifact:{artifact}", "mutation", label, basis, _script(original + "\nrm -f -- " + shlex.quote(artifact))))
        relative = artifact.lstrip("/")
        relative_path = Path(relative)
        candidates = [root / "environment" / relative_path]
        if relative_path.parts and relative_path.parts[0] in ("app", "workspace"):
            candidates.append(root / "environment" / Path(*relative_path.parts[1:]))
        candidates.append(root / "environment" / relative_path.name)
        source = next((p for p in candidates if p.is_file()), None)
        if source is None and not declared:
            q = shlex.quote(artifact)
            command = f'tmp=$(mktemp); if [ -f {q} ]; then cp -- {q} "$tmp"; else rm -f "$tmp"; fi\n' + original + f'\nif [ -f "$tmp" ]; then cp -- "$tmp" {q}; rm -f "$tmp"; fi'
            cases.append(Case(f"mutation:restore-artifact:{artifact}", "mutation", "unknown", basis + "; no pre-existing file; restore is a no-op baseline", _script(command)))
        elif source is None:
            cases.append(Case(f"mutation:restore-artifact:{artifact}", "mutation", "generation-failed", basis + "; original not found in environment/", _noop))
        else:
            data = source.read_bytes()
            import base64
            payload = base64.b64encode(data).decode()
            command = f"printf %s {shlex.quote(payload)} | base64 -d > {shlex.quote(artifact)}"
            cases.append(Case(f"mutation:restore-artifact:{artifact}", "mutation", label, basis, _script(original + "\n" + command)))
    # Recognize Python scripts and Python heredocs embedded in solve.sh.
    if re.search(r"python|\.py", original, re.I):
        op = r"(?:==|!=|<=|>=|(?<![<])<(?![<=])|(?<![>])>(?![>=]))"
        number = r"-?\d+"
        pattern = rf"(?P<op>{op})\s*(?P<right>{number})(?![\w.])|(?<![\w.])(?P<left>{number})\s*(?P<leftop>{op})"
        matches = list(re.finditer(pattern, original))
        if matches:
            rng = random.Random(seed)
            match = rng.choice(matches)
            group = "right" if match.group("right") is not None else "left"
            literal = match.group(group)
            changed = int(literal) + rng.choice((-1, 1))
            mutated = original[:match.start(group)] + str(changed) + original[match.end(group):]
            cases.append(Case("mutation:boundary-nudge", "mutation", "unknown", f"reference comparison literal {literal} changed to {changed}; seed={seed}", _script(mutated)))
    depths = []
    depth = 0
    for char in original:
        depths.append(depth)
        depth += (char == "(") - (char == ")")
    for stem, keyword, terminator in (
        ("drop-order-by", r"\bORDER\s+BY\b", r";"),
        ("drop-having", r"\bHAVING\b", r"\b(?:ORDER\s+BY|LIMIT|OFFSET|FETCH)\b|;"),
    ):
        offset = 0
        for line_number, line in enumerate(lines, 1):
            for match in re.finditer(keyword, line, re.I):
                start = offset + match.start()
                if depths[start] != 0 or line[:match.start()].lstrip().startswith(("#", "--")):
                    continue
                end = next((offset + stop.start()
                            for stop in re.finditer(terminator, line, re.I)
                            if stop.start() >= match.end()
                            and (stem == "drop-order-by" or depths[offset + stop.start()] == 0)), None)
                if end is None or any(char in original[start:end] for char in ("'", '"', "`", "#")):
                    continue
                clause = original[start:end]
                mutated = original[:start] + original[end:]
                cases.append(Case(f"mutation:{stem}", "mutation", "unknown",
                                  f"reference line {line_number}: removed {clause!r}", _script(mutated)))
                break
            else:
                offset += len(line)
                continue
            break
    return cases


def mutations(package, seed: int = 0):
    try:
        return _mutations(package, seed)
    except Exception as exc:
        return [Case("mutation:generation-failed", "mutation", "generation-failed", f"generation failed: {exc}", _noop)]
