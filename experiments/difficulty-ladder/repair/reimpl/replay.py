import argparse
import ast
import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TMP = Path('/tmp').resolve()


def digest(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def file_digest(path):
    return digest(path.read_bytes())


def prepare(task, folder):
    generator = (task / "environment/generate.py").read_text()
    assert generator.count("Path('/app')") == 1
    subprocess.run([sys.executable, "-c", generator.replace("Path('/app')", "Path('.')")],
                   cwd=folder, check=True, timeout=10)
    shutil.copyfile(task / "instruction.md", folder / "instruction.md")
    return {str(p.relative_to(folder)): file_digest(p) for p in sorted(folder.rglob("*")) if p.is_file()}


def decode(node):
    return base64.b64decode(ast.literal_eval(node.args[0]))


def cases(task, folder):
    tree = ast.parse((task / "tests/verify.py").read_text())
    visible = next(decode(n.comparators[0]) for n in ast.walk(tree)
                   if isinstance(n, ast.Compare) and isinstance(n.comparators[0], ast.Call)
                   and isinstance(n.comparators[0].func, ast.Attribute) and n.comparators[0].func.attr == "b64decode")
    hidden = next(n for n in ast.walk(tree) if isinstance(n, ast.Tuple) and len(n.elts) == 3
                  and isinstance(n.elts[0], ast.Constant) and n.elts[0].value == "hidden")
    smoke = ast.parse((folder / "tests/public_smoke.py").read_text())
    smoke_input = next(ast.literal_eval(n.args[0]).encode() for n in ast.walk(smoke)
                       if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "write_text")
    smoke_output = next(ast.literal_eval(n.comparators[0]).encode() for n in ast.walk(smoke)
                        if isinstance(n, ast.Compare))
    return {"visible": ((folder / "input.json").read_bytes(), visible),
            "hidden": (decode(hidden.elts[1]), decode(hidden.elts[2])),
            "smoke": (smoke_input, smoke_output)}


def reference(task, folder):
    source = (folder / "program.py").read_text()
    script = (task / "solution/solve.sh").read_text()
    line = next(l for l in script.splitlines() if l.startswith("for name, old, new in "))
    pairs = ast.literal_eval(line.removeprefix("for name, old, new in ").removesuffix(":"))
    for name, old, new in pairs:
        assert source.count(old) == 1, name
        source = source.replace(old, new)
    path = folder / "reference.py"
    path.write_text(source)
    return path


def execute(program, input_path, output_path):
    subprocess.run([sys.executable, str(program), str(input_path), str(output_path)], check=True, timeout=15)
    return output_path.read_bytes()


def compare(probe, entry, record=False):
    task = ROOT / "tasks" / probe
    attempt = HERE / probe / entry
    suffix = {"attempt-1": "", "attempt-2": "-second", "attempt-3": "-third", "confirmation": "-confirmation"}[entry]
    source = TMP / f"difficulty-ladder-repair-reimpl-{probe}{suffix}"
    with tempfile.TemporaryDirectory(prefix="repair-reimpl-") as directory:
        folder = Path(directory)
        inputs = prepare(task, folder)
        if probe == "b1" and entry.startswith("attempt-"):
            shutil.copyfile(HERE / probe / "superseded-spec.md", folder / "SPEC.md")
            inputs["SPEC.md"] = file_digest(folder / "SPEC.md")
        elif entry == "confirmation":
            inputs = {name: inputs[name] for name in ("SPEC.md", "input.json", "instruction.md")}
        if record and not (attempt / "implementation.py").exists():
            assert all(file_digest(source / name) == expected for name, expected in inputs.items())
            shutil.copyfile(source / "implementation.py", attempt / "implementation.py")
            shutil.copyfile(source / "output.json", attempt / "output.json")
        ref = reference(task, folder)
        implementation = folder / "implementation.py"
        shutil.copyfile(attempt / "implementation.py", implementation)
        outputs = {}
        for name, (input_data, expected) in cases(task, folder).items():
            input_path = folder / f"{name}-input.json"
            output_path = folder / f"{name}-output.json"
            ref_output = folder / f"{name}-reference.json"
            input_path.write_bytes(input_data)
            actual_reference = execute(ref, input_path, ref_output)
            assert actual_reference == expected, name
            actual = execute(implementation, input_path, output_path)
            archived = attempt / ("output.json" if name == "visible" else f"{name}-output.json")
            if record and name != "visible":
                archived.write_bytes(actual)
            assert archived.read_bytes() == actual, name
            outputs[name] = {"input": digest(input_data), "reference": digest(expected),
                             "independent": digest(actual), "match": actual == expected}
        match = all(case["match"] for case in outputs.values())
        return {"attempt": entry, "context": "fresh", "prompt": file_digest(attempt / "prompt.md"),
                "implementation": file_digest(attempt / "implementation.py"),
                "inputs": inputs, "outputs": outputs, "match": match}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    summary = json.loads((ROOT / "summary.json").read_text())
    required = {name for name, data in summary.items() if data.get("admitted")}
    if (HERE / "b1" / "confirmation").is_dir():
        required.add("b1")
    if {p.name for p in HERE.iterdir() if p.is_dir() and p.name != "__pycache__"} != required:
        raise ValueError("Independent comparison directory set differs from admitted probes")
    result = {}
    for probe in sorted(required):
        entries = [compare(probe, p.name, args.record) for p in sorted((HERE / probe).iterdir()) if p.is_dir()]
        if probe == "b1" and any(e["attempt"] == "confirmation" for e in entries):
            previous = [e for e in entries if e["attempt"] != "confirmation"]
            current = [e for e in entries if e["attempt"] == "confirmation"]
            result[probe] = {"attempts": current, "superseded_attempts": previous, "match": all(e["match"] for e in current)}
        else:
            result[probe] = {"attempts": entries, "match": any(e["match"] for e in entries)}
        for entry in entries:
            print(f"{probe} {entry['attempt']}: match={entry['match']}")
    target = ROOT / "reimpl.json"
    if args.record:
        target.write_text(json.dumps(result, indent=2) + "\n")
    elif json.loads(target.read_text()) != result:
        raise ValueError("Independent comparison evidence differs")
    print(f"{sum(e['match'] for e in result.values())}/{len(required)} current comparisons matched")
    return int(not all(e["match"] for e in result.values()))


if __name__ == "__main__":
    sys.exit(main())
