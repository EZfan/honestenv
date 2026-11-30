import argparse
from collections import Counter
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import tempfile
import time
import uuid

from honestenv.freeze import digest_json, task_digest
from honestenv.runner import DockerRunner

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TMP = Path("/tmp").resolve()
RAW = Path.home() / "difficulty-ladder-raw" / "spec"
ERRORS = TMP / "difficulty-ladder-spec-errors"
MODEL_LABEL = "Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint"
URL = "http://127.0.0.1:8770/v1"
PROBES = {
    "a1": ("A", "Stack machine", "machine"),
    "a2": ("A", "Warehouse booking ledger", "ledger"),
    "a3": ("A", "Tile canvas", "canvas"),
    "b1": ("B", "Expression language", "language"),
    "b2": ("B", "Pattern matcher", "pattern"),
    "b3": ("B", "Spreadsheet evaluator", "sheet"),
}
UNTESTED_REASONS = {
    "b2": "model run interrupted by host restart; recovery pending",
    "b3": "model run interrupted by host restart; recovery pending",
}
HEADER = ("| Rung | Probe | Task | Lever (reference source lines) | Reference lines | "
          "Solve rate | ≤ 2/3 | Median turns | Finish distribution | Median wall s | Failure evidence |")
DIVIDER = "| --- | --- | --- | --- | ---: | --- | --- | ---: | --- | ---: | --- |"


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def load(path):
    return json.loads(path.read_text()) if path.exists() else {}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_lines(probe):
    solution = HERE / "tasks" / probe / "solution/solve.sh"
    if not solution.exists():
        return None
    lines = solution.read_text().splitlines()
    start = next(i for i, v in enumerate(lines) if v.endswith("<<'PYTHON'"))
    end = lines.index("PYTHON", start)
    return end - start - 1


def failure_evidence(trials):
    evidence = []
    for index, record in enumerate(trials, 1):
        if record["reward"] == 1.0:
            continue
        turns = record["turns"]
        labels = {
            "truncated": [v["turn"] for v in turns if v["finish_reason"] == "length"],
            "empty command": [v["turn"] for v in turns if not v["command"] and v["finish_reason"] != "length"
                              and not (record["finish"] == "done" and v is turns[-1])],
            "heredoc append": [v["turn"] for v in turns if ">>" in v["command"] and "<<" in v["command"]],
            "file read": [v["turn"] for v in turns if re.search(r"\b(cat|head|tail|sed|nl)\s+[^\n]*\.(json|py|expected|out)\b", v["command"])
                          and "<<" not in v["command"]],
            "command failure": [v["turn"] for v in turns if v["rc"] not in (None, 0)],
        }
        parts = [f"{label} turns {','.join(map(str, indices))}" for label, indices in labels.items() if indices]
        if record["finish"] == "done":
            parts.append(f"DONE turn {len(turns)} with reward 0")
        elif record["finish"] == "max-turns":
            parts.append(f"turn budget exhausted at {len(turns)}")
        evidence.append(f"T{index}: " + "; ".join(parts))
    return " / ".join(evidence) or "—"


def calculate():
    gates = load(HERE / "gates.json")
    summary = {}
    unexpected = {p.parent.name for p in (HERE / "records").rglob("trial-*.json")} - PROBES.keys()
    if unexpected:
        raise ValueError(f"unexpected record directories: {sorted(unexpected)}")
    for probe, (rung, name, _) in PROBES.items():
        row = dict(rung=rung, task=name, reference_lines=source_lines(probe))
        lo, hi = (120, 180) if rung == "A" else (250, 400)
        if row["reference_lines"] is not None and not lo <= row["reference_lines"] <= hi:
            raise ValueError(f"{probe}: reference length outside registered interval")
        folder = HERE / "records" / probe
        paths = sorted(folder.glob("trial-*.json"))
        if not paths:
            reason = UNTESTED_REASONS.get(probe, gates.get(probe, {}).get("reason", "not yet measured"))
            row.update(status="untested", reason=reason)
        else:
            if len(paths) > 3 or [p.name for p in paths] != [f"trial-{i}.json" for i in range(1, len(paths)+1)]:
                raise ValueError(f"{probe}: invalid trial sequence")
            trials = [load(p) for p in paths]
            config = trials[0]["config"]
            if config["model"] != MODEL_LABEL or any(t["config"] != config for t in trials):
                raise ValueError(f"{probe}: inconsistent trial config")
            if config["task_digest"] != digest_json(task_digest(HERE / "tasks" / probe)):
                raise ValueError(f"{probe}: task changed after measurement")
            limits = dict(trials=3, max_turns=30, max_tokens=512, temperature=0,
                          command_timeout=60, output_chars=4000, base_url=URL, seed=0,
                          agent_user="agent", prompt_version="react-v1",
                          task=(HERE / "tasks" / probe).relative_to(ROOT).as_posix())
            if any(config.get(k) != v for k, v in limits.items()):
                raise ValueError(f"{probe}: protocol changed")
            if any(t["status"] != "complete" or t["reward"] not in (0.0, 1.0) for t in trials):
                raise ValueError(f"{probe}: incomplete or invalid trial")
            if len(paths) != 3:
                row.update(status="untested", completed_trials=len(paths),
                           reason=f"{len(paths)}/3 complete; " + UNTESTED_REASONS.get(probe, "measurement pending"),
                           record_sha256={p.name: digest(p) for p in paths})
                summary[probe] = row
                continue
            passed = sum(t["reward"] == 1.0 for t in trials)
            row.update(status="complete", solved=passed, solve_rate=f"{passed}/3",
                       admitted=passed <= 2,
                       median_turns=statistics.median(len(t["turns"]) for t in trials),
                       median_wall_s=statistics.median(t["wall_s"] for t in trials),
                       finish=dict(sorted(Counter(t["finish"] for t in trials).items())),
                       failure_evidence=failure_evidence(trials),
                       record_sha256={p.name: digest(p) for p in paths})
        summary[probe] = row
    return summary


def table(summary):
    lines = [HEADER, DIVIDER]
    for probe, row in summary.items():
        count = str(row["reference_lines"]) if row["reference_lines"] else "—"
        lever = "120–180" if row["rung"] == "A" else "250–400"
        front = f"| {row['rung']} | {probe} | {row['task']} | {lever} | {count} |"
        if row["status"] == "untested":
            lines.append(front + f" untested | — | — | — | — | {row['reason']} |")
        else:
            finish = ", ".join(f"{k}: {v}" for k, v in row["finish"].items())
            admitted = "yes" if row["admitted"] else "no"
            lines.append(front + f" {row['solve_rate']} | {admitted} | {row['median_turns']} | "
                         f"{finish} | {row['median_wall_s']:.1f} | {row['failure_evidence']} |")
    return "\n".join(lines)


def update_results():
    summary = calculate()
    atomic_json(HERE / "summary.json", summary)
    path = HERE / "RESULTS.md"
    prior = path.read_text() if path.exists() else ""
    tail = prior.split("\n## Findings\n", 1)[1] if "\n## Findings\n" in prior else (
        "\nMeasurement is in progress. No difficulty conclusion is drawn from untested probes.\n\n"
        "## Next levers\n\nTo be determined after the registered trials.\n")
    path.write_text("# Specification length ladder\n\n" + table(summary) + "\n\n## Findings\n" + tail)


def verify_only():
    summary = calculate()
    if summary != load(HERE / "summary.json"):
        raise ValueError("summary.json differs from records")
    actual = (HERE / "RESULTS.md").read_text()
    rows = "\n".join(line for line in actual.splitlines() if line.startswith("|"))
    if rows != table(summary):
        raise ValueError("RESULTS.md differs from records")
    print("Records, hashes, summary, and table agree.")


def gate_check(root):
    result = subprocess.run(["honestenv", "check", str(root)], capture_output=True, text=True)
    return result.returncode, result.stdout + result.stderr


def reward(log, agent):
    match = re.search(rf"^  {agent}: (?:passed|failed) - Reward ([0-9.]+); expected", log, re.M)
    return float(match.group(1)) if match else None


def fresh_oracle(task):
    runner = DockerRunner(network="none")
    tag = "honestenv-spec-" + uuid.uuid4().hex[:16]
    cid = tag + "-oracle"
    built = False
    created = False
    def checked(result):
        if result.returncode:
            raise RuntimeError(result.stderr)
        return result
    try:
        checked(runner.build(task / "environment", tag, 600))
        built = True
        checked(runner.run(tag, cid, 60))
        created = True
        checked(runner.cp(task / "solution", f"{cid}:/solution", 60))
        started = time.monotonic()
        checked(runner._command(["exec", "-u", "agent", cid, "sh", "/solution/solve.sh"], 60))
        elapsed = time.monotonic() - started
        runner.copy_tests(task / "tests", cid, 60)
        checked(runner.exec(cid, ["sh", "/tests/test.sh"], 60))
        value = float(checked(runner.exec(cid, ["cat", "/logs/verifier/reward.txt"], 60)).stdout)
        return value, elapsed
    finally:
        container_cleanup = runner.rm(cid, 60) if created else None
        image_cleanup = runner.rm(tag, 60, image=True) if built else None
        if container_cleanup is not None:
            checked(container_cleanup)
        if image_cleanup is not None:
            checked(image_cleanup)


def gate(probe):
    task = HERE / "tasks" / probe
    ERRORS.mkdir(parents=True, exist_ok=True)
    rc, log = gate_check(task)
    (ERRORS / f"{probe}-reference.log").write_text(log)
    result = dict(reference_rc=rc, oracle=reward(log, "oracle"), nop=reward(log, "nop"))
    with tempfile.TemporaryDirectory(prefix="spec-naive-") as tmp:
        copy = Path(tmp) / probe
        shutil.copytree(task, copy)
        shutil.copy2(HERE / "naive" / (probe + ".sh"), copy / "solution/solve.sh")
        rc, log = gate_check(copy)
        (ERRORS / f"{probe}-naive.log").write_text(log)
        result.update(naive_rc=rc, naive=reward(log, "oracle"))
    expected = dict(reference_rc=0, oracle=1.0, nop=0.0, naive_rc=1, naive=0.0)
    if result != expected:
        raise ValueError(f"{probe}: gate mismatch: {result}")
    value, elapsed = fresh_oracle(task)
    if value != 1.0 or elapsed >= 15:
        raise ValueError(f"{probe}: fresh oracle reward={value}, seconds={elapsed}")
    result.update(fresh_oracle=value, oracle_wall_s=elapsed)
    print(f"{probe}: {result}", flush=True)
    return result


def gates(probes, record):
    prior = load(HERE / "gates.json")
    for probe in probes:
        result = gate(probe)
        if record:
            prior[probe] = result
            atomic_json(HERE / "gates.json", prior)
            update_results()
        else:
            previous = prior[probe]
            if {k: v for k, v in result.items() if k != "oracle_wall_s"} != {
                    k: v for k, v in previous.items() if k != "oracle_wall_s"}:
                raise ValueError(f"{probe}: gate data differs from recorded values")
    print("Gate checks passed.", flush=True)


def wait_loaded(model):
    deadline = time.monotonic() + 900
    while True:
        result = subprocess.run(["curl", "-sS", "--noproxy", "*", "-m", "5", URL + "/models"],
                                capture_output=True, text=True)
        if result.returncode == 0:
            try:
                if any(entry.get("loaded") is True and entry.get("id") == model
                       for entry in json.loads(result.stdout)["data"]):
                    return
            except (ValueError, KeyError, TypeError):
                pass
        if time.monotonic() >= deadline:
            raise RuntimeError("model not loaded after 15 minutes")
        time.sleep(min(60, max(0, deadline - time.monotonic())))


def archive_completed(probe, raw):
    folder = HERE / "records" / probe
    changed = False
    for index in range(1, 4):
        source = raw / f"trial-{index}.json"
        if not source.exists():
            break
        text = source.read_text()
        trial = json.loads(text)
        if trial["status"] != "complete":
            break
        old = '"model": ' + json.dumps(trial["config"]["model"])
        new = '"model": ' + json.dumps(MODEL_LABEL)
        if text.count(old) != 1:
            raise ValueError(f"{probe}: ambiguous model field")
        archived = text.replace(old, new, 1)
        folder.mkdir(parents=True, exist_ok=True)
        target = folder / source.name
        if target.exists():
            if target.read_text() != archived:
                raise ValueError(f"{probe}: archived trial {index} differs from raw source")
            continue
        temporary = target.with_suffix(".tmp")
        temporary.write_text(archived)
        temporary.replace(target)
        changed = True
        print(f"{probe}: archived trial {index}", flush=True)
    if changed:
        update_results()


def run_trial(probe, model):
    raw = RAW / probe
    raw.mkdir(parents=True, exist_ok=True)
    ERRORS.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    task = HERE / "tasks" / probe
    with (TMP / "difficulty-ladder-trial.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        wait_loaded(model)
        with (ERRORS / f"{probe}-trial.log").open("a") as log:
            cmd = ["honestenv", "trial", str(task), "--base-url", URL, "--model", model,
                   "--out", str(raw), "--trials", "3"]
            proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            while proc.poll() is None:
                archive_completed(probe, raw)
                time.sleep(15)
            archive_completed(probe, raw)
            if proc.returncode:
                raise RuntimeError(f"{probe}: trial exited {proc.returncode}")
    if len(list((HERE / "records" / probe).glob("trial-*.json"))) != 3:
        raise ValueError(f"{probe}: incomplete trial set")
    print(f"{probe}: archived three complete trials", flush=True)


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify-only", action="store_true")
    mode.add_argument("--gates", action="store_true")
    mode.add_argument("--record-gates", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--rung", choices=["A", "B"])
    parser.add_argument("--probe", choices=tuple(PROBES))
    args = parser.parse_args()
    probes = [p for p, (rung, _, _) in PROBES.items()
              if (args.rung is None or rung == args.rung) and (args.probe is None or p == args.probe)]
    if args.verify_only:
        verify_only()
    elif args.gates or args.record_gates:
        gates(probes, args.record_gates)
    else:
        if not args.model:
            parser.error("--model is required for trials")
        registered = load(HERE / "gates.json")
        for probe in probes:
            if probe not in registered or registered[probe].get("oracle") != 1.0:
                raise ValueError(f"{probe}: gates not passed")
            if (HERE / "records" / probe / "trial-3.json").exists():
                continue
            run_trial(probe, args.model)


if __name__ == "__main__":
    main()
