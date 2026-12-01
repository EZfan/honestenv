import argparse
import ast
from collections import Counter
from datetime import datetime
import difflib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import uuid

from honestenv.package import load
from honestenv.runner import DockerRunner

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
PROBES = ("a1", "a2", "a3", "b1", "b2", "b3")
TITLES = {
    "a1": "Account charge report",
    "a2": "Lot inventory report",
    "a3": "Room allocation report",
    "b1": "Freight settlement report",
    "b2": "Equipment maintenance report",
    "b3": "Text collection index",
}
SPEC_CHECKS = {
    "a1": {
        "rounding": "with exact halves rounded up",
        "status": "Include exactly paid and settled lines",
        "quantity": "Clamp quantity to [0,100]",
        "cap": "capped at 3000 basis points",
        "threshold": "waived when net is at least 5000",
        "duplicate": "retain the last occurrence before filtering",
    },
    "a2": {
        "unit": "case = 12",
        "ordering": "ascending (sequence,event_id) order",
        "duplicate": "Retain only the first occurrence of each event_id",
        "lot-order": "ascending lot-name order",
        "shortage": "shortage by unmet demand",
        "discard": "adds the actual number removed to discarded",
    },
    "a3": {
        "duration": "duration is positive and at most 240",
        "cancelled": "valid only if uncancelled",
        "adjacency": "Exactly adjacent intervals do not overlap",
        "priority": "descending priority, ascending start",
        "setup": "[start-setup,end)",
        "duplicate": "Retain the last occurrence of each request_id",
    },
    "b1": {
        "performance": "deduplication must take expected linear time",
        "duplicate": "Retain the last occurrence of each shipment_id",
        "weight": "billable grams divided by 1000 rounded up",
        "bulk": "billable kg is at least 10",
        "status": "Only paid and cleared shipments contribute",
        "remote": "ordinary per-kg rates are 100, 140, 200 cents",
        "insurance": "cap declared_cents at 20000 cents",
        "fuel": "fuel_bp basis points of freight alone",
        "handling": "Handling rates per piece",
        "ranking": "descending total then ascending customer",
    },
    "b2": {
        "performance": "Deduplication must take expected linear time",
        "duplicate": "Retain the first occurrence of each event_id",
        "ordering": "ascending sequence then ascending event_id",
        "status": "status closed or approved",
        "unit": "hour is 60",
        "threshold": "current cycle is at least 180 minutes",
        "reset": "resets current cycle to zero",
        "idle": "only to idle, not to current cycle",
        "repair": "capped at 360 minutes",
        "severity": "severity high or critical also increments urgent",
    },
    "b3": {
        "performance": "Deduplication must take expected linear time",
        "duplicate": "Retain the last occurrence of each document_id",
        "status": "status public or internal",
        "normalization": "Unicode NFKC",
        "casefold": "Python casefold, not lower",
        "stopwords": "not exactly the, and, of or strasse",
        "length": "length is at least 2 Unicode characters",
        "title": "score (3 × title + body)",
        "docfreq": "number of distinct documents containing the term at least once",
        "ranking": "descending score then ascending token",
    },
}
INTERACTIONS = {
    "b1": ("weight", "bulk", [{"shipment_id": "one", "customer": "client", "status": "paid", "zone": "local", "pieces": 1, "actual_g": 9501, "length_cm": 0, "width_cm": 0, "height_cm": 0, "declared_cents": 0, "fuel_bp": 0}]),
    "b2": ("unit", "threshold", [{"event_id": "one", "asset": "machine", "sequence": 0, "kind": "run", "status": "closed", "duration": 3, "unit": "hour", "severity": "none"}]),
    "b3": ("casefold", "stopwords", [{"document_id": "one", "collection": "general", "status": "public", "title": "", "body": "Straße"}]),
}
MODEL = "Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint"
BASE = "http://127.0.0.1:8770/v1"
ENV = dict(os.environ, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
TMP = Path('/tmp').resolve()
RAW = Path.home() / "difficulty-ladder-raw" / "repair"
ERRORS = TMP / "difficulty-ladder-repair-errors"
HONESTENV = Path(sys.executable).with_name("honestenv")


def read(path, default=None):
    return json.loads(path.read_text()) if path.exists() else default


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked(result):
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    return result.stdout


def check(task):
    result = subprocess.run([str(HONESTENV), "check", str(task)], text=True, capture_output=True, env=ENV)
    print(result.stdout, result.stderr, flush=True)
    rewards = dict((k, float(v)) for k, v in re.findall(r"^  (oracle|nop): (?:passed|failed) - Reward ([0-9.]+);", result.stdout, re.M))
    return result.returncode, rewards


def repairs(task):
    solver = (task / "solution/solve.sh").read_text()
    line = next(line for line in solver.splitlines() if line.startswith("for name, old, new in "))
    values = ast.literal_eval(line.removeprefix("for name, old, new in ").removesuffix(":"))
    if len({name for name, _, _ in values}) != len(values):
        raise RuntimeError(f"{task.name}: duplicate deviation ID")
    return solver, line, values


def visible_file(task, name):
    tree = ast.parse((task / "environment/generate.py").read_text())
    return next(ast.literal_eval(node.value.args[0]) for node in tree.body
                if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)
                and name in ast.unparse(node.value.func))


def check_spec(task, values):
    phrases = SPEC_CHECKS[task.name]
    spec = visible_file(task, "SPEC.md")
    if set(phrases) != {name for name, _, _ in values} or any(p not in spec for p in phrases.values()):
        raise RuntimeError(f"{task.name}: specification and deviation list mismatch")


def interaction_evidence(task, values):
    first, second, data = INTERACTIONS[task.name]
    original = visible_file(task, "program.py")
    variants = {"correct": set(), "first": {first}, "second": {second}, "both": {first, second}}
    hashes = {}
    with tempfile.TemporaryDirectory(prefix="repair-interaction-") as directory:
        folder = Path(directory)
        input_path = folder / "input.json"
        output_path = folder / "output.json"
        program_path = folder / "program.py"
        input_path.write_text(json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n")
        for label, omitted in variants.items():
            source = original
            for name, old, new in values:
                if name not in omitted:
                    source = source.replace(old, new)
            program_path.write_text(source)
            subprocess.run([sys.executable, str(program_path), str(input_path), str(output_path)], check=True, timeout=5)
            hashes[label] = digest(output_path)
        if hashes["both"] != hashes["first"] or hashes["first"] == hashes["correct"] or hashes["second"] == hashes["correct"]:
            raise RuntimeError(f"{task.name}: no masking interaction")
        return {"masking": first, "masked": second, "input_sha256": digest(input_path), "output_sha256": hashes}


def direct(task, tag, solver, smoke=False):
    runner = DockerRunner()
    cid = "repair-gate-" + uuid.uuid4().hex
    verifier = cid + "-verify"
    with tempfile.TemporaryDirectory(prefix="repair-gate-") as directory:
        script = Path(directory) / "solve.sh"
        script.write_text(solver)
        try:
            checked(runner.run(tag, cid, 60))
            if smoke:
                checked(runner.exec(cid, ["python", "/app/tests/public_smoke.py"], 10))
            checked(runner.cp(script, cid + ":/tmp/solve.sh", 60))
            start = time.monotonic()
            solution = runner.exec(cid, ["timeout", "60", "bash", "/tmp/solve.sh"], 70)
            elapsed = time.monotonic() - start
            checked(runner.run(tag, verifier, 60))
            runner.copy_app(cid, verifier)
            runner.copy_tests(task / "tests", verifier, 60)
            checked(runner.exec(verifier, ["bash", "/tests/test.sh"], 60))
            reward = float(checked(runner.exec(verifier, ["cat", "/logs/verifier/reward.txt"], 60)).strip())
            return reward, solution.returncode, round(elapsed, 3)
        finally:
            for name in (verifier, cid):
                result = runner.rm(name, 60)
                if result.returncode and "No such container" not in result.stderr:
                    checked(result)


def test_gates(probe, full=True):
    task = ROOT / "tasks" / probe
    if full:
        rc, rewards = check(task)
        if rc or rewards != {"oracle": 1.0, "nop": 0.0}:
            raise RuntimeError(f"{probe}: {rc}, {rewards}")
        with tempfile.TemporaryDirectory(prefix="repair-naive-") as directory:
            copy = Path(directory) / probe
            shutil.copytree(task, copy)
            shutil.copyfile(ROOT / "naive" / f"{probe}.sh", copy / "solution/solve.sh")
            rc, naive = check(copy)
            if not rc or naive.get("oracle") != 0.0:
                raise RuntimeError(f"{probe}: naive {rc}, {naive}")
    runner = DockerRunner()
    tag = "repair-gate-" + uuid.uuid4().hex
    try:
        checked(runner.build(task / "environment", tag, 600))
        solver, line, values = repairs(task)
        check_spec(task, values)
        reward, rc, seconds = direct(task, tag, solver, smoke=True)
        if reward != 1.0 or rc or seconds >= 5:
            raise RuntimeError(f"{probe}: direct oracle {reward}, {rc}, {seconds}")
        if not full:
            for name, script in (("nop", "#!/bin/sh\nexit 0\n"), ("naive", (ROOT / "naive" / f"{probe}.sh").read_text())):
                score, status, elapsed = direct(task, tag, script)
                if score != 0.0 or status:
                    raise RuntimeError(f"{probe}: {name} {score}, {status}")
                print(f"{probe} {name}: {score}, rc={status}, {elapsed}s", flush=True)
        variants = {}
        performance = None
        for name, _, _ in values:
            remaining = [item for item in values if item[0] != name]
            variant = solver.replace(line, "for name, old, new in " + repr(remaining) + ":")
            reward, rc, duration = direct(task, tag, variant)
            if reward != 0.0:
                raise RuntimeError(f"{probe}: {name} variant reward {reward}")
            if name == "performance" and rc != 124:
                raise RuntimeError(f"{probe}: performance variant {rc}, {duration}")
            if name != "performance" and rc != 0:
                raise RuntimeError(f"{probe}: {name} variant did not run: {rc}")
            if name == "performance":
                performance = dict(timed_out=True, timeout_s=60, returncode=rc, elapsed_s=duration)
            variants[name] = reward
            print(f"{probe} {name}: {reward}, rc={rc}, {duration}s", flush=True)
        result = dict(oracle=1.0, nop=0.0, naive=0.0, oracle_seconds=seconds,
                      defect_variants=variants, task_sha256=load(task).content_hash)
        if performance:
            result["performance_variant"] = performance
            result["interaction"] = interaction_evidence(task, values)
        return result
    finally:
        checked(runner.rm(tag, 60, image=True))


def gates(probes, record=False):
    path = ROOT / "gates.json"
    previous = read(path, {})
    for probe in probes:
        actual = test_gates(probe, full=record)
        if record:
            previous[probe] = actual
            save(path, previous)
        else:
            expected = previous[probe].copy()
            expected.pop("oracle_seconds")
            actual.pop("oracle_seconds")
            for entry in (expected, actual):
                if "performance_variant" in entry:
                    entry["performance_variant"].pop("elapsed_s")
            if expected != actual:
                raise RuntimeError(f"{probe}: gate mismatch")
    print("Gates verified:", ", ".join(probes), flush=True)


def verify_gate_table():
    recorded = read(ROOT / "gates.json", {})
    for probe in PROBES:
        task = ROOT / "tasks" / probe
        gate = recorded.get(probe, {})
        if gate.get("task_sha256") != load(task).content_hash:
            raise RuntimeError(f"{probe}: gate task digest mismatch")
        _, _, values = repairs(task)
        expected = {name: 0.0 for name, _, _ in values}
        if (gate.get("oracle") != 1.0 or gate.get("nop") != 0.0 or gate.get("naive") != 0.0
                or gate.get("defect_variants") != expected):
            raise RuntimeError(f"{probe}: gate table differs")
    if set(recorded) != set(PROBES):
        raise RuntimeError("Gate probe set differs")


def evidence(records, probe):
    patterns = {
        "truncated reply": lambda t: t["finish_reason"] == "length",
        "truncated output": lambda t: "[truncated " in t["output"],
        "source read": lambda t: bool(re.search(r"\b(cat|sed|head|tail|nl|grep)\b", t["command"])) and "program.py" in t["command"],
        "file append": lambda t: ">>" in t["command"],
        "empty command": lambda t: "[no-op: empty command]" in t["output"],
        "command timeout": lambda t: t["timed_out"],
        "nonzero command exit": lambda t: t["rc"] not in (None, 0),
    }
    out = []
    for i, record in enumerate(records, 1):
        if record["reward"] == 1.0 and probe != "b3":
            continue
        details = []
        if record["reward"] == 0.0:
            for label, condition in patterns.items():
                turns = [str(t["turn"]) for t in record["turns"] if condition(t)]
                if turns:
                    details.append(label + " " + ",".join(turns))
        if probe == "b3":
            generation = [t for t in record["turns"] if "/app/program.py /app/input.json /app/output.json" in t["command"]]
            successful = [t for t in generation if t["rc"] == 0 and not t["timed_out"]]
            if record["reward"] == 1.0:
                if not successful:
                    raise RuntimeError("b3: missing successful output generation")
                details.append(f"output written at turn {successful[-1]['turn']}; final verifier reward 1.0")
            else:
                details.append("output generation timed out at turn " + ",".join(str(t["turn"]) for t in generation if t["timed_out"]) + "; no successful generation")
            last = record["turns"][-1]
            if "reply truncated" in last["output"]:
                details.append("last reply truncated")
            elif "public smoke passed" in last["output"]:
                details.append("last command passed smoke test")
        details.append(f'{record["finish"]} at turn {len(record["turns"])}')
        out.append(f"trial {i}: " + "; ".join(details))
    return "; ".join(out) or "None"


def ledger():
    by_probe = {}
    records_root = ROOT / "records"
    if records_root.exists() and any(p.name not in PROBES for p in records_root.iterdir()):
        raise RuntimeError("Unknown record directory")
    for probe in PROBES:
        task = ROOT / "tasks" / probe
        paths = sorted((ROOT / "records" / probe).glob("trial-*.json"))
        entry = {"probe": probe, "rung": probe[0].upper(), "task": TITLES[probe]}
        if task.is_dir():
            solver, _, values = repairs(task)
            check_spec(task, values)
            source = visible_file(task, "program.py")
            fixed = source
            for name, old, new in values:
                if fixed.count(old) != 1:
                    raise RuntimeError(f"{probe}: ambiguous repair {name}")
                fixed = fixed.replace(old, new)
            entry.update(source_lines=len(source.splitlines()), defects=len(values),
                         diff_lines=sum(1 for x in difflib.ndiff(source.splitlines(), fixed.splitlines())
                                        if x.startswith(("+ ", "- "))), reference_lines=len(solver.splitlines()))
        if paths:
            if len(paths) > 3 or sorted(p.name for p in paths[0].parent.iterdir()) != [f"trial-{i}.json" for i in range(1, len(paths) + 1)]:
                raise RuntimeError(f"{probe}: incomplete records")
            records = [read(p) for p in paths]
            configs = [r["config"] for r in records]
            expected = dict(model=MODEL, base_url=BASE, trials=3, max_turns=30, max_tokens=512,
                            temperature=0.0, seed=0, command_timeout=60, output_chars=4000,
                            prompt_version="react-v1", task=str(task.relative_to(REPO)), agent_user="agent")
            if not all(r["status"] == "complete" and r["reward"] in (0.0, 1.0) for r in records):
                raise RuntimeError(f"{probe}: incomplete trial")
            if any(c != configs[0] for c in configs) or any(configs[0].get(k) != v for k, v in expected.items()):
                raise RuntimeError(f"{probe}: config mismatch")
            from honestenv.freeze import task_digest, digest_json
            if configs[0]["task_digest"] != digest_json(task_digest(task)):
                raise RuntimeError(f"{probe}: task digest mismatch")
            entry.update(records_sha256={p.name: digest(p) for p in paths})
            if len(records) < 3:
                entry.update(solve_rate="untested", completed_trials=len(records),
                             failure_modes=f"{len(records)}/3 complete; incomplete trial group")
                by_probe[probe] = entry
                continue
            passed = sum(r["reward"] == 1.0 for r in records)
            entry.update(solved=passed, solve_rate=f"{passed}/3", admitted=passed <= 2,
                         median_turns=statistics.median(len(r["turns"]) for r in records),
                         median_wall_s=round(statistics.median(r["wall_s"] for r in records), 3),
                         finish=dict(sorted(Counter(r["finish"] for r in records).items())),
                         failure_modes=evidence(records, probe))
        else:
            entry.update(solve_rate="untested")
        by_probe[probe] = entry
    return by_probe


def render(summary):
    lines = ["# Repair difficulty ladder", "", "| Rung | Probe | Task | Knob (source lines / defects / changed lines) | Reference script lines | Solve rate | Admitted | Median turns | Finish | Median wall s | Failure modes |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for p in PROBES:
        e = summary[p]
        knob = f'{e.get("source_lines", "-")} / {e.get("defects", "-")} / {e.get("diff_lines", "-")}'
        finish = ", ".join(f"{k}: {v}" for k, v in e.get("finish", {}).items()) or "-"
        cells = [e["rung"], p, e["task"], knob, e.get("reference_lines", "-"), e["solve_rate"],
                 e.get("admitted", "-"), e.get("median_turns", "-"), finish, e.get("median_wall_s", "-"),
                 e.get("failure_modes", "-")]
        lines.append("| " + " | ".join(map(str, cells)) + " |")
    admitted = [p for p, e in summary.items() if e.get("admitted")]
    untested = [p for p, e in summary.items() if e["solve_rate"] == "untested"]
    lines.extend(["", "## Conclusion", ""])
    for rung in ("A", "B"):
        measured = [e for e in summary.values() if e["rung"] == rung and e["solve_rate"] != "untested"]
        if measured:
            sizes = [e["source_lines"] for e in measured]
            defects = sorted({e["defects"] for e in measured})
            lines.append(f"Rung {rung}: {min(sizes)}–{max(sizes)} lines, " + ", ".join(map(str, defects)) +
                         f" deviations; {sum(e['solved'] for e in measured)}/{3 * len(measured)} solved trials, "
                         f"{sum(e['admitted'] for e in measured)}/{len(measured)} measured probes admitted.")
        else:
            lines.append(f"Rung {rung}: not measured.")
    lines.extend(["", "Admitted probes: " + (", ".join(admitted) or "none") + ".",
                  "Untested probes: " + (", ".join(untested) or "none") + "."])
    if not untested and any(summary[p]["admitted"] for p in PROBES if p.startswith("b")) and any(not summary[p]["admitted"] for p in PROBES if p.startswith("b")):
        lines.append("The larger source and deviation count did not guarantee admission: rung B contains both admitted and non-admitted probes.")
    comparison = read(ROOT / "reimpl.json", {})
    if comparison:
        lines.extend(["", "## Independent implementation comparison", ""])
        for probe, result in sorted(comparison.items()):
            attempts = result["attempts"]
            lines.append(f"{probe}: {sum(a['match'] for a in attempts)}/{len(attempts)} independent implementations matched the visible, hidden and smoke outputs.")
            for attempt in attempts:
                files = ", ".join(f"`{name}`" for name in sorted(attempt["inputs"]))
                lines.append(f"The {probe} {attempt['attempt']} implementer was given only {files}.")
        if "b1" in comparison and comparison["b1"].get("superseded_attempts"):
            previous = comparison["b1"]["superseded_attempts"]
            lines.append(f"Under the superseded b1 statement, {sum(a['match'] for a in previous)}/{len(previous)} independent implementations matched. Each was given only `instruction.md`, `SPEC.md`, `program.py`, `input.json` and `tests/public_smoke.py`. They applied the cap to the insurance charge rather than the declared value. The clarified sentence explicitly caps the declared value before applying the basis-point rate; a fresh implementation from the statement alone confirmed the reading. The earlier b1 trial records are excluded from the archive and reported statistics: 0/3 solved (done at turns 22 and 17, max-turns at 30), which would have met the numerical admission criterion under the superseded wording.")
        elif "b1" in comparison and not comparison["b1"]["match"]:
            lines.append("The independent implementations applied the 20,000-cent cap to the insurance charge rather than the declared value. The reference applies it to the declared value before multiplying by the basis-point rate. The insurance sentence in the specification does not distinguish these readings explicitly. The probe meets the numerical admission criterion but fails independent implementation agreement; its difficulty is unconfirmed. The task was not changed after measurement.")
    lines.extend(["", "## Next levers", "",
                  "Separate source size, deviation count, interacting deviations and the cost of the original algorithm in a controlled comparison. Hold the fixture definition fixed while testing a third rung of 350 source lines and 15 deviations.", ""])
    return "\n".join(lines)


def update(verify=False):
    if verify:
        verify_gate_table()
    summary = ledger()
    rendered = render(summary)
    if verify:
        if read(ROOT / "summary.json") != summary or (ROOT / "RESULTS.md").read_text() != rendered:
            raise RuntimeError("Summary or table differs from records")
        if any(e["solve_rate"] == "untested" for e in summary.values()):
            raise RuntimeError("Untested probes")
        print("Verified records and table:", len(summary), "probes")
    else:
        save(ROOT / "summary.json", summary)
        (ROOT / "RESULTS.md").write_text(rendered)


def wait_loaded(model):
    deadline = time.monotonic() + 900
    while True:
        try:
            result = subprocess.run(["curl", "-sS", "--noproxy", "*", "-m", "5", BASE + "/models"],
                                    capture_output=True, text=True)
            if result.returncode == 0 and any(m.get("loaded") is True and m.get("id") == model
                                               for m in json.loads(result.stdout)["data"]):
                return
        except (OSError, ValueError, KeyError):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("Local model not loaded after 15 minutes")
        time.sleep(min(60, deadline - time.monotonic()))


def run(probes, model, start_before=None):
    ERRORS.mkdir(parents=True, exist_ok=True)
    for probe in probes:
        task = ROOT / "tasks" / probe
        gate = read(ROOT / "gates.json", {}).get(probe)
        if not gate or gate["task_sha256"] != load(task).content_hash:
            raise RuntimeError(f"{probe}: missing successful gates")
        if (ROOT / "records" / probe / "trial-3.json").exists():
            ledger()
            continue
        raw = RAW / probe
        with (TMP / "difficulty-ladder-trial.lock").open("a") as lock:
            while True:
                if start_before is not None and time.time() >= start_before:
                    raise RuntimeError(f"{probe}: trial start cutoff reached")
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    time.sleep(10)
            for attempt in range(1, 3):
                wait_loaded(model)
                if start_before is not None and time.time() >= start_before:
                    raise RuntimeError(f"{probe}: trial start cutoff reached")
                with (ERRORS / f"{probe}-{attempt}.log").open("a") as log:
                    command = [str(HONESTENV), "trial", str(task.relative_to(REPO)), "--base-url", BASE,
                               "--model", model, "--out", str(raw), "--trials", "3"]
                    process = subprocess.Popen(command, cwd=REPO, env=ENV, stdout=log, stderr=subprocess.STDOUT)
                    while process.poll() is None:
                        archive_completed(raw, probe, model)
                        time.sleep(10)
                    archive_completed(raw, probe, model)
                if process.returncode == 0:
                    break
            else:
                raise RuntimeError(f"{probe}: trial exited {process.returncode}")
        if not (ROOT / "records" / probe / "trial-3.json").exists():
            raise RuntimeError(f"{probe}: missing complete trial records")
        update()
        print("Archived", probe, flush=True)


def archive_completed(raw, probe, model):
    target = ROOT / "records" / probe
    for i in range(1, 4):
        path = raw / f"trial-{i}.json"
        if not path.exists():
            break
        content = path.read_text()
        record = json.loads(content)
        if record["status"] != "complete":
            break
        if record["config"]["model"] != model:
            raise RuntimeError(f"{probe}: invalid raw record")
        old = '"model": ' + json.dumps(model)
        if content.count(old) != 1:
            raise RuntimeError(f"{probe}: unexpected model encoding")
        redacted = content.replace(old, '"model": ' + json.dumps(MODEL), 1)
        target.mkdir(parents=True, exist_ok=True)
        archived = target / path.name
        if archived.exists():
            if archived.read_text() != redacted:
                raise RuntimeError(f"{probe}: existing archive differs")
            continue
        archived.write_text(redacted)
        update()
        print(f"Archived {probe}/{path.name}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--gates", action="store_true")
    parser.add_argument("--record-gates", action="store_true")
    parser.add_argument("--rung", choices=["a", "b"])
    parser.add_argument("--probe", choices=PROBES)
    parser.add_argument("--start-before", type=datetime.fromisoformat)
    parser.add_argument("--summarize", action="store_true")
    args = parser.parse_args()
    probes = [p for p in PROBES if (not args.rung or p.startswith(args.rung)) and (not args.probe or p == args.probe)]
    if args.verify_only:
        update(verify=True)
    elif args.gates or args.record_gates:
        gates(probes, args.record_gates)
    elif args.summarize:
        update()
    elif args.model:
        run(probes, args.model, args.start_before.timestamp() if args.start_before else None)
    else:
        parser.error("--model required for trials")


if __name__ == "__main__":
    main()
