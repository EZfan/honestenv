import argparse
import ast
import base64
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PROBES = ("c1", "c2", "c3")
PROMPT = """Directory: {directory}

Independently implement the program specified by instruction.md and SPEC.md in this directory. The visible input is input.json. Read only those three files; do not read any other project file, previous implementation, tests or solution. Write implementation.py in this directory. The command-line interface must be python implementation.py INPUT OUTPUT. Run it on input.json to produce output.json. Use Python 3.12 standard library only. Do not use containers or network. Report the two output filenames and whether execution succeeded.
"""


def sha(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def file_sha(path):
    return sha(path.read_bytes())


def prepare(task, target):
    if target.exists():
        raise ValueError("Input folder already exists")
    target.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        subprocess.run([sys.executable, str(task / "environment/generate.py"), "--root", str(folder)],
                       check=True, timeout=15)
        for name in ("SPEC.md", "input.json"):
            shutil.copyfile(folder / name, target / name)
    shutil.copyfile(task / "instruction.md", target / "instruction.md")
    return {file.name: file_sha(file) for file in target.iterdir()}


def named_assignment(path, name):
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return node.value
    raise ValueError(f"Missing {name}")


def decode(path, name):
    return base64.b64decode(ast.literal_eval(named_assignment(path, name).args[0]))


def cases(task, folder):
    verifier = task / "tests/verify.py"
    smoke = task / "environment/tests/public_smoke.py"
    smoke_input = json.dumps(ast.literal_eval(named_assignment(smoke, "sample"))).encode()
    return {
        "visible": ((folder / "input.json").read_bytes(), decode(verifier, "VISIBLE")),
        "hidden": (decode(verifier, "HIDDEN_INPUT"), decode(verifier, "HIDDEN_OUTPUT")),
        "smoke": (smoke_input, ast.literal_eval(named_assignment(smoke, "expected"))),
    }


def reference(task, file):
    raw = (task / "environment/program.py").read_text()
    solver = (task / "solution/solve.sh").read_text()
    line = next(line for line in solver.splitlines() if line.startswith("for name, old, new in "))
    changes = ast.literal_eval(line[len("for name, old, new in "):-1])
    for key, old, new in changes:
        if raw.count(old) != 1:
            raise ValueError(f"Nonunique replacement: {key}")
        raw = raw.replace(old, new)
    file.write_text(raw)


def run(program, input_path, output_path):
    subprocess.run([sys.executable, "-I", str(program), str(input_path), str(output_path)],
                   check=True, timeout=15)
    return output_path.read_bytes()


def record(probe, attempt, source=None):
    task = ROOT / "tasks" / probe
    target = HERE / probe / attempt
    if source:
        target.mkdir(parents=True, exist_ok=False)
        for name in ("implementation.py", "output.json"):
            shutil.copyfile(source / name, target / name)
        (target / "prompt.md").write_text(PROMPT.format(directory=source))
    with tempfile.TemporaryDirectory() as directory:
        folder = Path(directory)
        inputs = prepare(task, folder / "given")
        if source:
            if any(file_sha(source / name) != info for name, info in inputs.items()):
                raise ValueError("Input changed")
        ref = folder / "reference.py"
        reference(task, ref)
        results = {}
        for name, (data, expected) in cases(task, folder / "given").items():
            inp, ref_out, independent_out = (folder / f"{name}-{label}.json" for label in ("input", "reference", "independent"))
            inp.write_bytes(data)
            actual_reference = run(ref, inp, ref_out)
            if actual_reference != expected:
                raise ValueError(f"{probe}: embedded expected output differs from reference for {name}")
            independent = run(target / "implementation.py", inp, independent_out)
            archived = target / ("output.json" if name == "visible" else f"{name}-output.json")
            if source and name != "visible":
                archived.write_bytes(independent)
            if archived.read_bytes() != independent:
                raise ValueError(f"{probe}: archived independent output differs for {name}")
            results[name] = dict(input=sha(data), reference=sha(actual_reference),
                                 independent=sha(independent), match=actual_reference == independent)
        return dict(attempt=attempt, context="fresh", prompt=file_sha(target / "prompt.md"),
                    implementation=file_sha(target / "implementation.py"), inputs=inputs,
                    outputs=results, match=all(case["match"] for case in results.values()))


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="action", required=True)
    make = commands.add_parser("prepare")
    make.add_argument("probe", choices=PROBES)
    make.add_argument("target", type=Path)
    add = commands.add_parser("record")
    add.add_argument("probe", choices=PROBES)
    add.add_argument("attempt")
    add.add_argument("source", type=Path)
    commands.add_parser("verify")
    args = parser.parse_args()
    path = ROOT / "reimpl.json"
    if args.action == "prepare":
        print(json.dumps(prepare(ROOT / "tasks" / args.probe, args.target), indent=2))
    elif args.action == "record":
        entry = record(args.probe, args.attempt, args.source)
        table = json.loads(path.read_text()) if path.exists() else {}
        probe = table.setdefault(args.probe, {"attempts": [], "match": False})
        probe["attempts"].append(entry)
        probe["match"] = entry["match"]
        path.write_text(json.dumps(table, indent=2) + "\n")
        print(json.dumps(entry, indent=2))
        if not entry["match"]:
            sys.exit(1)
    else:
        table = json.loads(path.read_text())
        if set(table) != set(PROBES):
            raise ValueError("Incomplete independent implementations")
        for probe in PROBES:
            attempts = [record(probe, entry["attempt"]) for entry in table[probe]["attempts"]]
            if table[probe] != dict(attempts=attempts, match=attempts[-1]["match"]) or not attempts[-1]["match"]:
                raise ValueError(f"{probe}: comparison mismatch")
        print("Independent implementation comparisons verified")


if __name__ == "__main__":
    main()
