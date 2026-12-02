import argparse
from collections import Counter
from datetime import datetime
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import statistics
import subprocess
import sys
import time
from zoneinfo import ZoneInfo

from honestenv.freeze import digest_json, task_digest
from honestenv.package import load

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parents[1]
RAW = Path.home() / "difficulty-ladder-raw" / "reply-budget"
MODEL = "Qwen3.8-27B (MLX 8-bit) served locally via an OpenAI-compatible endpoint"
BASE = "http://127.0.0.1:8770/v1"
MAX_TOKENS = 2048
PROBES = ("repair/b3", "rules/b1", "rules/b2", "rules/b3")
HONESTENV = Path(sys.executable).with_name("honestenv")
CUTOFF = datetime(2026, 12, 1, 22, 30, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()


def read(path):
    return json.loads(path.read_text())


def expected_config(probe):
    slice_name, name = probe.split("/")
    root = ROOT / slice_name
    task = root / "tasks" / name
    config = read(root / "records" / name / "trial-1.json")["config"]
    if config["model"] != MODEL or config["max_tokens"] != 512:
        raise RuntimeError(f"{probe}: frozen configuration differs")
    gate = read(root / "gates.json")[name]
    digest = digest_json(task_digest(task))
    if config["task_digest"] != digest:
        raise RuntimeError(f"{probe}: frozen record task digest differs")
    if slice_name == "repair":
        if gate["task_sha256"] != load(task).content_hash:
            raise RuntimeError(f"{probe}: frozen gate task hash differs")
    elif gate["task_digest"] != digest:
        raise RuntimeError(f"{probe}: frozen gate task digest differs")
    return dict(config, max_tokens=MAX_TOKENS)


def check_record(record, expected):
    if (record["status"] != "complete" or record["config"] != expected
            or record["reward"] not in (0.0, 1.0) or record["verify_rc"] != 0
            or record["finish"] not in ("done", "max-turns")
            or not 1 <= len(record["turns"]) <= expected["max_turns"]):
        raise RuntimeError("Trial does not match the recorded protocol")


def redact(content, model, expected):
    record = json.loads(content)
    if record["config"]["model"] != model:
        raise RuntimeError("Raw trial model differs")
    old = '"model": ' + json.dumps(model)
    if content.count(old) != 1:
        raise RuntimeError("Unexpected model encoding")
    redacted = content.replace(old, '"model": ' + json.dumps(MODEL), 1)
    check_record(json.loads(redacted), expected)
    return redacted


def archive_path(probe):
    slice_name, name = probe.split("/")
    return ROOT / slice_name / "records-reply-budget" / name


def archive_completed(raw, probe, model):
    target = archive_path(probe)
    expected = expected_config(probe)
    for i in range(1, 4):
        path = raw / f"trial-{i}.json"
        if not path.exists():
            break
        content = path.read_text()
        if json.loads(content)["status"] != "complete":
            break
        redacted = redact(content, model, expected)
        target.mkdir(parents=True, exist_ok=True)
        archived = target / path.name
        if archived.exists():
            if archived.read_text() != redacted:
                raise RuntimeError(f"{probe}: existing archive differs")
            continue
        archived.write_text(redacted)
        print(f"Archived {probe}/{path.name}", flush=True)


def file_write(turn):
    cmd = turn["command"]
    if cmd.lstrip().startswith(("<tool_call>", "<function=")):
        return False
    header = cmd.split("\n", 1)[0] if "<<" in cmd else cmd
    try:
        lexer = shlex.shlex(header, posix=True, punctuation_chars="<>|&;")
        lexer.whitespace_split = True
        words = list(lexer)
    except ValueError:
        words = []
    redirects = any(w in (">", ">>") and i + 1 < len(words)
                    and words[i + 1] not in ("/dev/null", "&")
                    for i, w in enumerate(words))
    return redirects or bool(re.search(
        r"\b(?:sed\s+-i\b|tee\b|write_text\(|write_bytes\(|open\([^\n]*,\s*['\"][wax])", cmd))


def program_run(turn):
    cmd = turn["command"]
    script = re.search(r"(?:^|[;\n&|]\s*)\s*(?:python(?:3)?\s+[^-\s][^\s]*\.py(?:\s|$)|(?:bash|sh)\s+[^ ]+\.sh|\./[^\s]+)", cmd)
    inline = re.search(r"(?:^|[;\n&|]\s*)\s*python(?:3)?\s+(?:-c\b|-?\s*<<|-(?:\s|$))", cmd)
    return bool(script or (inline and file_write(turn)))


def trial_stats(record):
    turns = record["turns"]
    return {
        "finish": record["finish"], "reward": record["reward"], "turns": len(turns),
        "wall_seconds": record["wall_s"],
        "replies_cut_by_limit": sum(t["finish_reason"] == "length" for t in turns),
        "first_file_write": next((t["turn"] for t in turns if file_write(t)), None),
        "first_program_run": next((t["turn"] for t in turns if program_run(t)), None),
    }


def failure_modes(records):
    evidence = []
    ending_failures = 0
    for i, item in enumerate(records, 1):
        turns = item["turns"]
        parts = []
        truncated = [str(t["turn"]) for t in turns if t["finish_reason"] == "length"]
        empty = [str(t["turn"]) for t in turns if not t["command"] and t["finish_reason"] != "length"
                 and not (item["finish"] == "done" and t["turn"] == len(turns))]
        timeouts = [str(t["turn"]) for t in turns if t["timed_out"]]
        nonzero = [str(t["turn"]) for t in turns if t["rc"] not in (None, 0)]
        markup = [str(t["turn"]) for t in turns if t["command"].lstrip().startswith(("<tool_call>", "<function="))]
        reads = [str(t["turn"]) for t in turns if re.search(r"\b(?:cat|head|tail|ls|wc)\b", t["command"]) and ">" not in t["command"]]
        writes = [str(t["turn"]) for t in turns if file_write(t)]
        counts = Counter(t["command"] for t in turns if t["command"])
        repeated = [command for command, count in counts.items() if count > 1]
        if item["reward"] == 0.0 and (str(turns[-1]["turn"]) in markup or (
                len(turns) > 1 and turns[-1]["command"] in repeated
                and turns[-1]["command"] == turns[-2]["command"])):
            ending_failures += 1
        if item["reward"] == 1.0 and item["finish"] == "done" and not (
                truncated or empty or timeouts or nonzero or repeated or len(writes) > 1):
            continue
        for label, indices in (("2048-token truncation", truncated), ("empty command", empty),
                               ("command timeout", timeouts), ("nonzero command exit", nonzero),
                               ("invalid tool markup", markup), ("file inspection", reads), ("file writes", writes)):
            if indices:
                parts.append(label + " at " + ",".join(indices))
        for command in repeated:
            parts.append("identical command at " + ",".join(str(t["turn"]) for t in turns if t["command"] == command))
        parts.append(f'{item["finish"]} at {len(turns)}; reward {item["reward"]}')
        evidence.append(f"T{i}: " + ", ".join(parts))
    return "; ".join(evidence) or "None observed", ending_failures


def ledger():
    for slice_name in ("repair", "rules"):
        directory = ROOT / slice_name / "records-reply-budget"
        expected = {p.split("/")[1] for p in PROBES if p.startswith(slice_name + "/")}
        if directory.exists() and not {p.name for p in directory.iterdir()} <= expected:
            raise RuntimeError(f"{slice_name}: unexpected probe directory")
    result = {}
    for probe in PROBES:
        slice_name, name = probe.split("/")
        expected = expected_config(probe)
        frozen = read(ROOT / slice_name / "summary.json")[name]
        if frozen["admitted"] is not True:
            raise RuntimeError(f"{probe}: not admitted in frozen results")
        directory = archive_path(probe)
        paths = sorted(directory.iterdir()) if directory.exists() else []
        if len(paths) > 3 or [p.name for p in paths] != [f"trial-{i}.json" for i in range(1, len(paths) + 1)]:
            raise RuntimeError(f"{probe}: unexpected record set")
        records = [read(p) for p in paths]
        for record in records:
            check_record(record, expected)
        failure_evidence, ending_failures = failure_modes(records)
        row = {
            "solve_rate_512": frozen["solve_rate"],
            "solve_rate_2048": "not measured",
            "completed_trials": len(records),
            "trials": [trial_stats(r) for r in records],
            "max_completion_tokens": max((t["completion_tokens"] for r in records for t in r["turns"]), default=0),
            "unsolved_repeated_or_tool_call": ending_failures,
            "record_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
        }
        if len(records) == 3:
            solved = sum(r["reward"] == 1.0 for r in records)
            row.update(solve_rate_2048=f"{solved}/3", admitted_2048=solved <= 2,
                       median_turns=statistics.median(len(r["turns"]) for r in records),
                       finish=dict(sorted(Counter(r["finish"] for r in records).items())),
                       median_wall_seconds=round(statistics.median(r["wall_s"] for r in records), 3),
                       replies_cut_by_limit=sum(t["replies_cut_by_limit"] for t in row["trials"]),
                       failure_evidence=failure_evidence)
        result[probe] = row
    return result


def render(summary):
    lines = [
        "# Reply-budget control",
        "",
        "The frozen protocol is unchanged except for the reply limit: 2048 rather than 512 tokens per reply. "
        "One local model is served through an OpenAI-compatible endpoint. "
        "Thinking is disabled according to the server-side check recorded in docs/difficulty-calibration.md, which ran separately from these trials. "
        "Admission at 2048 means only that at most two of three trials solved the task.",
        "",
        "| Slice | Probe | Solve rate at 512 | Solve rate at 2048 | Admitted at 2048 | Median turns | Finish | Median wall seconds | Replies cut by the limit | Failure evidence at 2048 |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for probe, row in summary.items():
        slice_name, name = probe.split("/")
        measured = row["solve_rate_2048"] != "not measured"
        values = [slice_name, name, row["solve_rate_512"], row["solve_rate_2048"]]
        if measured:
            values.extend(["yes" if row["admitted_2048"] else "no", row["median_turns"],
                           ", ".join(f"{k}: {v}" for k, v in row["finish"].items()),
                           row["median_wall_seconds"], row["replies_cut_by_limit"], row["failure_evidence"]])
        else:
            values.extend(["—"] * 6)
        lines.append("| " + " | ".join(map(str, values)) + " |")
    measured = sum("admitted_2048" in row for row in summary.values())
    admitted = sum(row.get("admitted_2048") is True for row in summary.values())
    trials = [trial for row in summary.values() for trial in row["trials"]]
    longest = max(row["max_completion_tokens"] for row in summary.values())
    unsolved = sum(trial["reward"] == 0.0 for trial in trials)
    ending_failures = sum(row["unsolved_repeated_or_tool_call"] for row in summary.values())
    ending_note = ""
    if trials:
        limit_note = (f"No reply reached the 2048-token limit (longest {longest:,} tokens)"
                      if longest < MAX_TOKENS and not any(t["replies_cut_by_limit"] for t in trials)
                      else f"The longest reply contained {longest:,} tokens")
        ending_note = (f" {limit_note}; {ending_failures} of the {unsolved} unsolved trials end in a repeated command "
                       "or in a tool-call block sent as the command.")
    lines.extend(["", "## Conclusion", "",
                  f"Of the {len(summary)} selected probes admitted at 512 tokens, {measured} were measured at 2048 tokens. "
                  f"{admitted} remained admitted and {measured - admitted} solved all three trials; "
                  f"{len(summary) - measured} were not measured." + ending_note,
                  "", "The task packages and their independent implementation checks are the frozen versions.", ""])
    return "\n".join(lines)


def update(verify=False):
    summary = ledger()
    table = render(summary)
    data = json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
    json_path = ROOT / "reply-budget.json"
    md_path = ROOT / "REPLY-BUDGET.md"
    if verify:
        if json_path.read_text() != data or md_path.read_text() != table:
            raise RuntimeError("Reply-budget ledger or table differs from records")
        print(f"Verified reply-budget records and table: {len(summary)} probes")
    else:
        json_path.write_text(data)
        md_path.write_text(table)


def wait_loaded():
    deadline = time.monotonic() + 900
    while True:
        try:
            result = subprocess.run(["curl", "-sS", "--noproxy", "*", "-m", "5", BASE + "/models"],
                                    capture_output=True, text=True)
            if result.returncode == 0:
                models = [m["id"] for m in json.loads(result.stdout)["data"] if m.get("loaded") is True]
                if len(models) == 1:
                    return models[0]
        except (OSError, ValueError, KeyError):
            pass
        if time.monotonic() >= deadline:
            raise RuntimeError("Local model not loaded after 15 minutes")
        time.sleep(min(60, deadline - time.monotonic()))


def run(probe, trials):
    if trials != 3:
        raise ValueError("Frozen trial count is three")
    expected_config(probe)
    raw = RAW / probe.replace("/", "-")
    raw.mkdir(parents=True, exist_ok=True)
    task = ROOT / probe.split("/")[0] / "tasks" / probe.split("/")[1]
    with (Path("/tmp").resolve() / "difficulty-ladder-trial.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        model = wait_loaded()
        if time.time() >= CUTOFF:
            raise RuntimeError("Trial start cutoff reached")
        command = [str(HONESTENV), "trial", str(task.relative_to(REPO)), "--base-url", BASE,
                   "--model", model, "--max-tokens", str(MAX_TOKENS), "--trials", str(trials), "--out", str(raw)]
        env = dict(os.environ, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
        with (RAW / (probe.replace("/", "-") + ".log")).open("a") as log:
            process = subprocess.Popen(command, cwd=REPO, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                while process.poll() is None:
                    archive_completed(raw, probe, model)
                    time.sleep(10)
                archive_completed(raw, probe, model)
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait()
                archive_completed(raw, probe, model)
        if process.returncode != 0:
            raise RuntimeError(f"{probe}: trial exited {process.returncode}")
    if len(list(archive_path(probe).glob("trial-*.json"))) != 3:
        raise RuntimeError(f"{probe}: not measured")


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--probe", choices=PROBES)
    mode.add_argument("--update", action="store_true")
    mode.add_argument("--verify-only", action="store_true")
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()
    if args.probe:
        run(args.probe, args.trials)
    else:
        update(args.verify_only)


if __name__ == "__main__":
    main()
