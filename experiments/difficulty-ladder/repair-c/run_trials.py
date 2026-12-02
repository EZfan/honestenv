import argparse
import ast
import difflib
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from collections import Counter
from itertools import groupby, zip_longest
from datetime import datetime, timezone, timedelta
from pathlib import Path

from honestenv.freeze import digest_json, task_digest
from honestenv.runner import DockerRunner

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[2]
TASKS = ROOT / "tasks"
PROBES = ("c1", "c2", "c3")
TITLES = {
    "c1": "Rainfall station report",
    "c2": "Gallery session report",
    "c3": "Bicycle network report",
}
MODEL = "Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint"
DAEMON = "isolated local Docker daemon"
BASE = "http://127.0.0.1:8770/v1"
RAW = Path.home() / "difficulty-ladder-raw" / "repair-c"
ERRORS = RAW.with_name("repair-c-errors")
HONESTENV = Path(sys.executable).with_name("honestenv")
GATE_TIME = datetime(2026, 12, 1, 22, 45, tzinfo=timezone(timedelta(hours=8)))
LOCK = Path("/tmp").resolve() / "difficulty-ladder-trial.lock"
ENV = dict(os.environ, NO_PROXY="127.0.0.1,localhost",
           no_proxy="127.0.0.1,localhost",
           PATH=str(HONESTENV.parent) + os.pathsep + os.environ.get("PATH", ""))


def read(path, default=None):
    return json.loads(path.read_text()) if path.is_file() else default


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2) + "\n")
    tmp.replace(path)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def frozen_hash(task):
    return digest_json(task_digest(task))


def repairs(task):
    script = (task / "solution/solve.sh").read_text()
    line = next(s for s in script.splitlines() if s.startswith("for name, old, new in "))
    values = ast.literal_eval(line[len("for name, old, new in "):-1])
    if len({v[0] for v in values}) != len(values):
        raise ValueError("Repeated repair ID")
    return script, line, values


def patched_source(task, omitted=()):
    source = (task / "environment/program.py").read_text()
    for name, old, new in repairs(task)[2]:
        if name in omitted:
            continue
        if source.count(old) != 1:
            raise ValueError(f"{task.name}: ambiguous patch {name}")
        source = source.replace(old, new)
    return source


def gate_wait():
    if not ENV.get("DOCKER_HOST", "").startswith("unix://"):
        raise RuntimeError("Set DOCKER_HOST to the authorized local socket")
    ERRORS.mkdir(parents=True, exist_ok=True)
    while True:
        now = datetime.now(GATE_TIME.tzinfo)
        if now < GATE_TIME:
            message = f"{now.isoformat()}: waiting for time gate"
        else:
            result = subprocess.run(["pgrep", "-f", "reply_budget.py"], capture_output=True, text=True)
            if result.returncode == 1 and not result.stdout.strip():
                message = f"{now.isoformat()}: time gate open; no matching process"
                with (ERRORS / "time-gate.log").open("a") as log:
                    print(message, file=log)
                print(message, flush=True)
                return
            if result.returncode not in (0, 1):
                raise RuntimeError("pgrep failed: " + result.stderr)
            message = f"{now.isoformat()}: reply budget process remains; waiting 300 s"
        with (ERRORS / "time-gate.log").open("a") as log:
            print(message, file=log)
        print(message, flush=True)
        time.sleep(min(300, (GATE_TIME-now).total_seconds()) if now < GATE_TIME else 300)


def checked(result):
    if result.returncode:
        raise RuntimeError(result.stdout + result.stderr)
    return result.stdout


def check_task(task):
    result = subprocess.run([str(HONESTENV), "check", str(task)], cwd=REPO,
                            env=ENV, text=True, capture_output=True, timeout=600)
    print(result.stdout, result.stderr, flush=True)
    scores = {key: float(value) for key, value in re.findall(
        r"^  (oracle|nop): (?:passed|failed) - Reward ([0-9.]+);", result.stdout, re.M)}
    return result.returncode, scores


class GateRunner(DockerRunner):
    def run(self, tag, name, timeout):
        return self._command(["run", "-d", "--name", name, "--network", "none",
                              "--cpus", "1", "--memory", "512m", tag,
                              "sh", "-c", "while :; do sleep 3600; done"], timeout)


def direct(runner, task, image, script, smoke=False):
    agent = "repair-c-" + uuid.uuid4().hex
    verifier = agent + "-verify"
    created = []
    with tempfile.TemporaryDirectory() as temp:
        solver = Path(temp) / "solve.sh"
        solver.write_text(script)
        try:
            checked(runner.run(image, agent, 60))
            created.append(agent)
            if smoke:
                checked(runner.exec(agent, ["python", "/app/tests/public_smoke.py"], 10))
            checked(runner.cp(solver, agent + ":/tmp/solve.sh", 60))
            start = time.monotonic()
            result = runner._command(["exec", "-u", "agent", agent, "timeout", "60", "bash", "/tmp/solve.sh"], 70)
            seconds = round(time.monotonic() - start, 3)
            if result.returncode not in (0, 124):
                raise RuntimeError(f"Solution execution failed: {result.returncode}: {result.stderr}")
            checked(runner.run(image, verifier, 60))
            created.append(verifier)
            runner.copy_app(agent, verifier)
            runner.copy_tests(task / "tests", verifier, 60)
            checked(runner.exec(verifier, ["bash", "/tests/test.sh"], 60))
            reward = float(checked(runner.exec(verifier, ["cat", "/logs/verifier/reward.txt"], 60)).strip())
            return reward, result.returncode, seconds
        finally:
            for container in reversed(created):
                checked(runner.rm(container, 60))


def assignment(path, name):
    tree = ast.parse(path.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError(f"Missing {name} in {path.name}")


def verify_interaction(task):
    sample = assignment(task / "environment/tests/public_smoke.py", "sample")[0]
    sample[{"c1": "station", "c2": "category", "c3": "origin"}[task.name]] = "Straße"
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        inp, out, program = (root / name for name in ("input.json", "output.json", "program.py"))
        inp.write_text(json.dumps([sample], sort_keys=True, separators=(",", ":")) + "\n")
        hashes = {}
        for label, omitted in (("correct", ()), ("first", ("casefold",)),
                               ("second", ("exclusion",)), ("both", ("casefold", "exclusion"))):
            program.write_text(patched_source(task, omitted))
            subprocess.run([sys.executable, str(program), str(inp), str(out)], check=True, timeout=5)
            hashes[label] = digest(out.read_bytes())
        if not hashes["both"] == hashes["first"] != hashes["correct"] or hashes["second"] == hashes["correct"]:
            raise RuntimeError(f"{task.name}: masking interaction failed")
        return dict(masking="casefold", masked="exclusion", input_sha256=digest(inp.read_bytes()), output_sha256=hashes)


def run_gate(probe, full):
    task = TASKS / probe
    if full:
        rc, scores = check_task(task)
        if rc != 0 or scores != {"oracle": 1.0, "nop": 0.0}:
            raise RuntimeError(f"{probe}: check failed: {rc}, {scores}")
    with tempfile.TemporaryDirectory() as tmp:
        clone = Path(tmp) / probe
        shutil.copytree(task, clone)
        shutil.copyfile(ROOT / "naive" / f"{probe}.sh", clone / "solution/solve.sh")
        naive_rc, naive_scores = check_task(clone)
        if naive_rc == 0 or naive_scores.get("oracle") != 0.0:
            raise RuntimeError(f"{probe}: naive unexpectedly passed: {naive_rc}, {naive_scores}")
    runner = GateRunner(network="none")
    image = "repair-c-" + uuid.uuid4().hex
    built = False
    try:
        checked(runner.build(task / "environment", image, 600))
        built = True
        script, line, values = repairs(task)
        reward, rc, seconds = direct(runner, task, image, script, smoke=True)
        print(f"{probe} oracle: {reward}, rc={rc}, {seconds}s", flush=True)
        if reward != 1.0 or rc or seconds >= 5:
            raise RuntimeError(f"{probe}: oracle failed runtime gate")
        result = dict(oracle=reward, nop=0.0, naive=0.0, oracle_seconds=seconds,
                      defect_variants={}, task_sha256=frozen_hash(task))
        if not full:
            nop, status, elapsed = direct(runner, task, image, "#!/bin/sh\nexit 0\n")
            if nop != 0.0 or status:
                raise RuntimeError(f"{probe}: nop replay failed")
            print(f"{probe} nop: {nop}, rc={status}, {elapsed}s", flush=True)
            return result
        for name, _, _ in values:
            variant = script.replace(line, "for name, old, new in " + repr([x for x in values if x[0] != name]) + ":")
            score, status, elapsed = direct(runner, task, image, variant)
            print(f"{probe} {name}: {score}, rc={status}, {elapsed}s", flush=True)
            if score != 0.0 or status != (124 if name == "performance" else 0):
                raise RuntimeError(f"{probe}: single deviation {name} failed gate")
            result["defect_variants"][name] = score
            if name == "performance":
                result["performance_variant"] = dict(timed_out=True, timeout_s=60, returncode=status, elapsed_s=elapsed)
        result["interaction"] = verify_interaction(task)
        return result
    finally:
        if built:
            checked(runner.rm(image, 60, image=True))


def verify_gate(probe, gate):
    expected = {name: 0.0 for name, _, _ in repairs(TASKS / probe)[2]}
    if (gate.get("task_sha256") != frozen_hash(TASKS / probe)
            or gate.get("oracle") != 1.0 or gate.get("nop") != 0.0 or gate.get("naive") != 0.0
            or gate.get("defect_variants") != expected
            or not 0 <= gate.get("oracle_seconds", 5) < 5
            or not gate.get("performance_variant", {}).get("timed_out")
            or gate.get("performance_variant", {}).get("returncode") != 124
            or gate.get("interaction") != verify_interaction(TASKS / probe)):
        raise RuntimeError(f"{probe}: gate table does not establish the required checks")


def gate_run(probes, record):
    gate_wait()
    os.environ.update(ENV)
    path = ROOT / "gates.json"
    entries = read(path, {})
    for probe in probes:
        if not record:
            verify_gate(probe, entries[probe])
        result = run_gate(probe, record)
        if record:
            verify_gate(probe, result)
            entries[probe] = result
            save(path, entries)
        else:
            for key in ("oracle", "nop", "naive", "task_sha256"):
                if result[key] != entries[probe][key]:
                    raise RuntimeError(f"{probe}: gate replay mismatch at {key}")
    print("Gate checks passed:", ", ".join(probes), flush=True)


def file_write(turn):
    command = turn["command"]
    shell_lines = []
    delimiter = None
    for line in command.splitlines():
        if delimiter:
            if line.strip() == delimiter:
                delimiter = None
            continue
        shell_lines.append(line)
        match = re.search(r"(?<!<)<<-?\s*['\"]?([A-Za-z_][A-Za-z_0-9]*)['\"]?", line)
        if match:
            delimiter = match.group(1)
    try:
        lexer = shlex.shlex("\n".join(shell_lines), posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:
        words = []
    redirection = any(word in (">", ">>") and index + 1 < len(words)
                      and words[index + 1] not in ("/dev/null", "&")
                      for index, word in enumerate(words))
    return redirection or bool(re.search(
        r"\b(?:sed\s+-i\b|tee\b|write_text\(|write_bytes\(|open\([^\n]*,\s*['\"][wax])", command))


def trial_stats(record):
    turns = record["turns"]
    return dict(reward=record["reward"], finish=record["finish"], turns=len(turns),
                wall_s=record["wall_s"],
                first_file_write=next((t["turn"] for t in turns if file_write(t)), None),
                first_successful_file_write=next((t["turn"] for t in turns if file_write(t) and t["rc"] == 0), None),
                first_program_run=next((t["turn"] for t in turns if re.search(
                    r"\bpython(?:3)?\s+(?:/app/)?program\.py\b", t["command"])), None),
                longest_identical_run=max((len(list(group)) for command, group in groupby(
                    turns, key=lambda t: t["command"]) if command), default=0),
                invalid_markup_turns=[t["turn"] for t in turns if t["command"].lstrip().startswith(
                    ("<tool_call>", "<function="))],
                replies_cut=sum(t["finish_reason"] == "length" for t in turns))


def failure_evidence(records):
    details = []
    for number, record in enumerate(records, 1):
        turns = record["turns"]
        predicates = {
            "2048-token truncation": lambda t: t["finish_reason"] == "length",
            "truncated command output": lambda t: "[truncated " in t["output"],
            "empty command": lambda t: "[no-op: empty command]" in t["output"],
            "command timeout": lambda t: t["timed_out"],
            "nonzero command exit": lambda t: t["rc"] not in (None, 0),
            "invalid tool markup": lambda t: t["command"].lstrip().startswith(("<tool_call>", "<function=")),
            "file inspection": lambda t: bool(re.search(r"\b(cat|sed|head|tail|nl|grep|ls|wc)\b", t["command"])) and ">" not in t["command"],
            "file writes": file_write,
        }
        events = []
        for label, match in predicates.items():
            indices = [str(turn["turn"]) for turn in turns if match(turn)]
            if indices:
                events.append(label + " at " + ",".join(indices))
        counts = Counter(t["command"] for t in turns if t["command"])
        repeated = [command for command, count in counts.items() if count > 1]
        for command in repeated:
            events.append("identical command at " + ",".join(str(t["turn"]) for t in turns if t["command"] == command))
        if record["finish"] == "done" and record["reward"] == 0.0:
            events.append("done with incorrect result")
        events.append(f"{record['finish']} at {len(turns)}; reward {record['reward']}")
        details.append(f"T{number}: " + ", ".join(events))
    return "; ".join(details).replace("|", "&#124;") or "None observed"

def summarize(strict=False, untested_reason=None):
    gates = read(ROOT / "gates.json", {})
    previous = read(ROOT / "summary.json", {})
    result = {}
    for probe in PROBES:
        task = TASKS / probe
        source = (task / "environment/program.py").read_text()
        script, _, values = repairs(task)
        fixed = patched_source(task)
        changed = sum(row.startswith(("+ ", "- ")) for row in difflib.ndiff(source.splitlines(), fixed.splitlines()))
        entry = dict(task=TITLES[probe], source_lines=len(source.splitlines()), defects=len(values),
                     diff_lines=changed, reference_lines=len(script.splitlines()))
        folder = ROOT / "records" / probe
        paths = sorted(folder.glob("trial-*.json"))
        if folder.exists() and sorted(p.name for p in folder.iterdir()) != [f"trial-{i}.json" for i in range(1, len(paths)+1)]:
            raise RuntimeError(f"{probe}: record sequence differs")
        if len(paths) > 3:
            raise RuntimeError(f"{probe}: surplus records")
        records = [read(path) for path in paths]
        if strict and len(records) != 3:
            raise RuntimeError(f"{probe}: expected exactly three complete records")
        if strict:
            verify_gate(probe, gates[probe])
        if records:
            expected = dict(model=MODEL, base_url=BASE, trials=3, max_turns=30, max_tokens=2048,
                            temperature=0.0, seed=0, command_timeout=60, output_chars=4000,
                            prompt_version="react-v1", agent_user="agent", task_digest=gates[probe]["task_sha256"],
                            task=str(task.relative_to(REPO)), pack_version=None, docker_host=DAEMON)
            if any(record["config"] != expected or record["status"] != "complete" or record["reward"] not in (0.0, 1.0)
                   for record in records):
                raise RuntimeError(f"{probe}: record config or status differs")
            entry["records_sha256"] = {path.name: digest(path.read_bytes()) for path in paths}
        if len(records) == 3:
            passed = sum(record["reward"] == 1.0 for record in records)
            command_lists = [[turn["command"] for turn in record["turns"]] for record in records]
            first_difference = next((turn for turn, commands in enumerate(zip_longest(*command_lists), 1)
                                     if len(set(commands)) > 1), None)
            entry.update(solved=passed, solve_rate=f"{passed}/3", admitted=passed <= 2,
                         median_turns=statistics.median(len(record["turns"]) for record in records),
                         median_wall_s=round(statistics.median(record["wall_s"] for record in records), 3),
                         finish=dict(sorted(Counter(record["finish"] for record in records).items())),
                         replies_cut=sum(t["finish_reason"] == "length" for r in records for t in r["turns"]),
                         failure_evidence=failure_evidence(records),
                         first_command_difference_turn=first_difference,
                         trials=[trial_stats(record) for record in records])
        else:
            reason = untested_reason or previous.get(probe, {}).get("untested_reason", "measurement not complete")
            entry.update(solve_rate="untested", completed_trials=len(records),
                         untested_reason=reason, failure_evidence=f"{len(records)}/3 complete; {reason}")
        result[probe] = entry
    return result


def render(summary):
    lines = ["# Repair rung C", "",
             "| Probe | Task | Knob (source lines / defects / changed lines) | Reference script lines | Solve rate at 2048 | Admitted | Median turns | Finish | Median wall seconds | Replies cut by the limit | Failure evidence |",
             "| " + " | ".join(["---"] * 11) + " |"]
    admitted, untested = [], []
    for probe in PROBES:
        row = summary[probe]
        knob = f"{row['source_lines']} / {row['defects']} / {row['diff_lines']}"
        finish = ", ".join(f"{key}: {value}" for key, value in row.get("finish", {}).items()) or "-"
        cells = [probe, row["task"], knob, row["reference_lines"], row["solve_rate"], row.get("admitted", "-"),
                 row.get("median_turns", "-"), finish, row.get("median_wall_s", "-"), row.get("replies_cut", "-"), row["failure_evidence"]]
        lines.append("| " + " | ".join(map(str, cells)) + " |")
        if row.get("admitted"):
            admitted.append(probe)
        if row["solve_rate"] == "untested":
            untested.append(probe)
    lines.extend(["", "## Conclusion", "",
                  "Admitted at 2048 tokens: " + (", ".join(admitted) or "none") + ".",
                  "The earlier b3 result was 2/3 at a 512-token reply cap and 2/3 in the separately run 2048-token reply-budget control.",
                  "Each row uses a distinct domain, so any difference is directional evidence rather than an isolated causal effect."])
    if untested:
        lines.append("Untested probes: " + ", ".join(untested) + ".")
    for probe in PROBES:
        if probe not in untested:
            row = summary[probe]
            lines.append(f"{probe} solved {row['solve_rate']} at the 2048-token cap.")
    identical = [probe for probe in PROBES if probe not in untested
                 and summary[probe]["first_command_difference_turn"] is None]
    if identical:
        names = identical[0] if len(identical) == 1 else ", ".join(identical[:-1]) + " and " + identical[-1]
        rates = "each solve rate above" if len(identical) == len(PROBES) else "each corresponding solve rate"
        lines.append(f"The three trials of {names} issued the same command at every turn, so {rates} describes one trajectory observed three times.")
    for probe in PROBES:
        if probe not in untested and summary[probe]["first_command_difference_turn"] is not None:
            lines.append(f"The three trials of {probe} first differed in their command lists at turn {summary[probe]['first_command_difference_turn']}.")
    if not untested:
        knobs = {"c1": "source length only", "c2": "deviation count only", "c3": "both dimensions"}
        qualifying = [knobs[p] for p in PROBES if summary[p]["admitted"]]
        lines.append("Settings meeting the numerical criterion: " + (", ".join(qualifying) or "none") + ".")
        failures = [trial for row in summary.values() for trial in row["trials"] if trial["reward"] == 0.0]
        loops = sum(trial["longest_identical_run"] >= 3 for trial in failures)
        unwritten = sum(trial["first_file_write"] is None for trial in failures)
        markup = sum(bool(trial["invalid_markup_turns"]) for trial in failures)
        incorrect = sum(trial["finish"] == "done" for trial in failures)
        lines.append(f"Among {len(failures)} unsuccessful trials, {loops} contained runs of at least three identical commands and {unwritten} contained no detected file-writing command. Invalid tool markup occurred in {markup} and completion with reward zero in {incorrect}.")
    lines.append("Admission counts verifier rewards. Command loops, reply truncation and malformed commands are execution failure modes; the records do not isolate implementation difficulty from those failures.")
    gates = read(ROOT / "gates.json", {})
    if gates:
        lines.extend(["", "## Docker gates", "",
                      "| Probe | Oracle | Nop | Naive | Zero-reward single-deviation variants | Reference seconds | Performance variant timeout |",
                      "| --- | --- | --- | --- | --- | --- | --- |"])
        for probe, gate in sorted(gates.items()):
            variants = gate["defect_variants"]
            zero = sum(score == 0.0 for score in variants.values())
            lines.append(f"| {probe} | {gate['oracle']} | {gate['nop']} | {gate['naive']} | {zero}/{len(variants)} | {gate['oracle_seconds']} | {gate['performance_variant']['elapsed_s']} s |")
    independent = read(ROOT / "reimpl.json", {})
    if independent:
        lines.extend(["", "## Independent implementation comparison", ""])
        for probe, entry in sorted(independent.items()):
            attempts = entry["attempts"]
            lines.append(f"{probe}: {sum(a['match'] for a in attempts)}/{len(attempts)} attempts matched visible, hidden and smoke outputs byte for byte.")
    lines.extend(["", "## Next levers", "",
                  "Repeat the most informative source-length and defect-count comparison in the same domain at the same reply cap; then vary the density of interacting deviations.", ""])
    return "\n".join(lines)


def update(strict=False, untested_reason=None):
    summary = summarize(strict, untested_reason)
    report = render(summary)
    if strict:
        if summary != read(ROOT / "summary.json") or report != (ROOT / "RESULTS.md").read_text():
            raise RuntimeError("Summary or results table mismatch")
        if set(read(ROOT / "gates.json", {})) != set(PROBES):
            raise RuntimeError("Gate probe set mismatch")
        print("Verified nine complete records and results table")
    else:
        save(ROOT / "summary.json", summary)
        (ROOT / "RESULTS.md").write_text(report)


def wait_loaded(model):
    deadline = time.monotonic() + 900
    while True:
        reply = subprocess.run(["curl", "-sS", "--noproxy", "*", "-m", "5", BASE + "/models"],
                               capture_output=True, text=True)
        if reply.returncode == 0:
            try:
                if any(item.get("id") == model and item.get("loaded") is True for item in json.loads(reply.stdout)["data"]):
                    return
            except (ValueError, KeyError, TypeError):
                pass
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError("Local model not loaded after 15 minutes")
        time.sleep(min(60, remaining))


def archive(probe, model):
    source = RAW / probe
    target = ROOT / "records" / probe
    for trial in range(1, 4):
        path = source / f"trial-{trial}.json"
        if not path.is_file():
            return
        original = path.read_text()
        data = json.loads(original)
        if data["status"] != "complete":
            return
        if data["config"]["model"] != model:
            raise RuntimeError(f"{probe}: raw model mismatch")
        old = '"model": ' + json.dumps(model)
        if original.count(old) != 1:
            raise RuntimeError(f"{probe}: unexpected model encoding")
        redacted = original.replace(old, '"model": ' + json.dumps(MODEL), 1)
        daemon = '"docker_host": ' + json.dumps(data["config"]["docker_host"])
        if redacted.count(daemon) != 1:
            raise RuntimeError(f"{probe}: unexpected daemon encoding")
        redacted = redacted.replace(daemon, '"docker_host": ' + json.dumps(DAEMON), 1)
        target.mkdir(parents=True, exist_ok=True)
        destination = target / path.name
        if destination.exists():
            if destination.read_text() != redacted:
                raise RuntimeError("Archived record differs from raw record")
        else:
            destination.write_text(redacted)
            update()
            print(f"Archived {probe}/{path.name}", flush=True)


def run(probes, model, max_tokens):
    gate_wait()
    if max_tokens != 2048:
        raise ValueError("Rung C measurements require --max-tokens 2048")
    gates = read(ROOT / "gates.json", {})
    independent = read(ROOT / "reimpl.json", {})
    for probe in probes:
        verify_gate(probe, gates[probe])
        if not independent.get(probe, {}).get("match"):
            raise RuntimeError(f"{probe}: independent implementation check incomplete")
        if (ROOT / "records" / probe / "trial-3.json").is_file():
            continue
        RAW.mkdir(parents=True, exist_ok=True)
        with LOCK.open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                wait_loaded(model)
                command = [str(HONESTENV), "trial", str((TASKS / probe).relative_to(REPO)),
                           "--base-url", BASE, "--model", model, "--max-tokens", str(max_tokens),
                           "--out", str(RAW / probe), "--trials", "3"]
                with (ERRORS / f"{probe}.log").open("a") as log:
                    process = subprocess.Popen(command, cwd=REPO, env=ENV, stdout=log, stderr=subprocess.STDOUT)
                    archive_error = None
                    while process.poll() is None:
                        try:
                            archive(probe, model)
                        except (OSError, ValueError, RuntimeError) as exc:
                            if str(exc) != archive_error:
                                print(f"{probe}: archive pending: {exc}", file=log, flush=True)
                            archive_error = str(exc)
                        time.sleep(10)
                    archive(probe, model)
                if process.returncode != 0:
                    raise RuntimeError(f"{probe}: trial process exited {process.returncode}")
                if not (ROOT / "records" / probe / "trial-3.json").exists():
                    raise RuntimeError(f"{probe}: incomplete trial group")
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)
        update()


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--verify-only", action="store_true")
    modes.add_argument("--gates", action="store_true")
    modes.add_argument("--record-gates", action="store_true")
    modes.add_argument("--summarize", action="store_true")
    parser.add_argument("--probe", choices=PROBES)
    parser.add_argument("--model")
    parser.add_argument("--max-tokens", type=int, default=512)
    parser.add_argument("--untested-reason")
    args = parser.parse_args()
    probes = (args.probe,) if args.probe else PROBES
    if args.verify_only:
        update(strict=True)
    elif args.gates or args.record_gates:
        gate_run(probes, args.record_gates)
    elif args.summarize:
        update(untested_reason=args.untested_reason)
    elif args.model:
        run(probes, args.model, args.max_tokens)
    else:
        parser.error("--model is required for trials")


if __name__ == "__main__":
    main()
