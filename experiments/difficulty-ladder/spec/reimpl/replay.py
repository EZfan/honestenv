import argparse
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SLICE = HERE.parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def constants(path):
    tree = ast.parse(path.read_text())
    names = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            key = node.targets[0].id
            if key in ("CASES", "FIXTURES"):
                names[key] = ast.literal_eval(node.value)
    return names


def task_inputs(probe):
    task = SLICE / "tasks" / probe
    data = constants(task / "tests/verify.py")
    cases = data["CASES"]
    assert sha(cases[0][0]) == data["FIXTURES"]["/app/tests/visible.json"]
    assert sha(cases[0][1]) == data["FIXTURES"]["/app/tests/visible.expected"]
    return task, cases


def reference_source(task):
    wrapper = (task / "solution/solve.sh").read_text()
    return wrapper.split("<<'PYTHON'\n", 1)[1].split("\nPYTHON\n", 1)[0] + "\n"


def prompt_text(probe, task, cases):
    directory = f"experiments/difficulty-ladder/spec/reimpl/{probe}"
    return (
        "Implement the following specification independently in Python 3.12 using only the standard library. "
        "Use only the specification and visible fixture bytes included below. Do not read any other task, "
        "solution, verifier, record, implementation, or repository file. Write your standalone source to "
        f"{directory}/implementation.py; create no other files in the repository. "
        "Return the worker completion receipt when finished. Do not run task checks or inspect withheld cases.\n\n"
        + (task / "instruction.md").read_text()
        + "\nVisible input (/app/tests/visible.json):\n\n```json\n"
        + cases[0][0].decode()
        + "```\n\nVisible output (/app/tests/visible.expected):\n\n```json\n"
        + cases[0][1].decode()
        + "```\n"
    )


def prepare(probe):
    task, cases = task_inputs(probe)
    directory = HERE / probe
    directory.mkdir(exist_ok=True)
    prompt = directory / "prompt.md"
    value = prompt_text(probe, task, cases)
    if prompt.exists() and prompt.read_text() != value:
        raise ValueError(f"{probe}: prompt differs")
    prompt.write_text(value)


def run(program, data, cwd):
    result = subprocess.run([sys.executable, "-I", str(program)], cwd=cwd,
                            input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=5)
    return result.returncode, result.stdout, result.stderr


def check_probe(probe, record):
    task, cases = task_inputs(probe)
    directory = HERE / probe
    prompt = directory / "prompt.md"
    source = directory / "implementation.py"
    if prompt.read_text() != prompt_text(probe, task, cases):
        raise ValueError(f"{probe}: prompt differs from visible specification")
    result = dict(prompt_sha256=sha(prompt.read_bytes()),
                  implementation_sha256=sha(source.read_bytes()),
                  reference_source_sha256=sha(reference_source(task).encode()),
                  cases=[])
    output_dir = directory / "cases"
    if record:
        output_dir.mkdir(exist_ok=True)
    expected_files = set()
    with tempfile.TemporaryDirectory(prefix="spec-reimpl-") as temp:
        temporary = Path(temp)
        reference = temporary / "reference.py"
        reference.write_text(reference_source(task))
        implementation = temporary / "implementation.py"
        implementation.write_bytes(source.read_bytes())
        for index, (data, expected) in enumerate(cases, 1):
            ref_rc, ref, ref_err = run(reference, data, temporary)
            if ref_rc != 0 or ref != expected:
                raise ValueError(f"{probe}: reference output differs for case {index}")
            rc, actual, error = run(implementation, data, temporary)
            stem = f"case-{index:02}"
            files = {
                stem + ".input.json": data,
                stem + ".reference.json": ref,
                stem + ".output.json": actual,
            }
            if error:
                files[stem + ".stderr.txt"] = error
            for name, value in files.items():
                path = output_dir / name
                expected_files.add(path)
                if record:
                    path.write_bytes(value)
                elif path.read_bytes() != value:
                    raise ValueError(f"{probe}: output file differs: {name}")
            result["cases"].append(dict(case=index, input_sha256=sha(data),
                                        reference_sha256=sha(ref), implementation_sha256=sha(actual),
                                        returncode=rc, matched=rc == 0 and actual == ref,
                                        stderr_sha256=sha(error)))
    if set(output_dir.iterdir()) != expected_files:
        raise ValueError(f"{probe}: extra or missing output file")
    result["matched"] = all(case["matched"] for case in result["cases"])
    return result


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--record", action="store_true")
    mode.add_argument("--verify-only", action="store_true")
    parser.add_argument("--probe", action="append")
    args = parser.parse_args()
    data = json.loads((SLICE / "summary.json").read_text())
    admitted = [probe for probe, row in data.items() if row.get("admitted")]
    selected = args.probe or admitted
    if not set(selected) <= set(admitted):
        raise ValueError("independent implementation may be prepared only for an admitted task")
    if args.prepare:
        for probe in selected:
            prepare(probe)
        print(f"Prepared {len(selected)} independent prompts.")
        return 0
    manifest = SLICE / "reimpl.json"
    prior = json.loads(manifest.read_text()) if manifest.exists() else {}
    result = dict(prior) if args.record else {}
    for probe in selected:
        result[probe] = check_probe(probe, args.record)
        print(f"{probe}: {sum(row['matched'] for row in result[probe]['cases'])}/{len(result[probe]['cases'])} cases matched")
    if args.record:
        manifest.write_text(json.dumps(result, indent=2) + "\n")
    elif result != prior or set(result) != set(admitted):
        raise ValueError("independent implementation manifest differs or is incomplete")
    return int(not all(row["matched"] for row in result.values()))


if __name__ == "__main__":
    sys.exit(main())
