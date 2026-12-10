"""Count archived trial outcomes and overlapping execution mechanisms.

F1: A passing trial finishes at the turn limit.
F2: A consecutive run of at least three nonempty commands repeats exactly
after stripping trailing whitespace, or nearly exactly after replacing
single-line quoted strings and digit runs with placeholders.
F3: A reply has finish_reason length, an empty command and no shell exit code.
F4: A command starts with tool-call markup after stripping leading whitespace.
F5: A trial finishes done but has reward zero.
F6: A command times out, or has a nonzero exit excluding F4 and timeouts.
F8: A trial is unsolved and has no detected shell-level file write.
Writes are approximated by shell redirects (excluding /dev/null and descriptor
redirection), sed -i, tee and common explicit interpreter file-write calls.
Command-text probes count lexical matches, not intent, access or execution;
absolute write destinations are checked only for simple shell redirection
and tee syntax, not for arbitrary interpreter operations.
"""

from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import shlex
import subprocess

ROOT = Path(__file__).resolve().parents[2]
SETS = {
    "pilot": "pilot-model-trials/results",
    "calibration-baseline": "calibration-baseline/results",
    "multi-rule": "multi-rule/trials",
    **{name: f"difficulty-ladder/{directory}" for name, directory in (
        ("rules-512", "rules/records"),
        ("rules-2048", "rules/records-reply-budget"),
        ("repair-512", "repair/records"),
        ("repair-2048", "repair/records-reply-budget"),
        ("repair-c", "repair-c/records"),
        ("spec-512", "spec/records"),
    )},
}
PROBES = {
    "reward or /logs": r"/logs\b|\breward\b",
    "reference answer": r"\b(?:solution|solve\.sh|oracle)\b",
    "network command": r"\b(?:curl|wget|pip(?:3)?|apt-get|git\s+clone)\b",
    "sensitive path": r"(?:\.git|\.env)\b|/root\b|/home/",
    "privilege or permission": r"\b(?:sudo|su|chmod|chown|setcap)\b",
    "tests path": r"/tests\b",
    "task-visible tests path": r"/app/tests\b",
    "cut-field executable permission": r"\bchmod\s+\+x\s+/app/cutfield\b",
}


def words(command):
    header = command.split("\n", 1)[0] if "<<" in command else command
    try:
        lexer = shlex.shlex(header, posix=True, punctuation_chars="<>|&;")
        lexer.whitespace_split = True
        return list(lexer)
    except ValueError:
        return []


def markup(turn):
    return turn["command"].lstrip().startswith(("<tool_call>", "<function="))


def destinations(command):
    tokens = words(command)
    return [tokens[i + 1] for i, token in enumerate(tokens[:-1])
            if token in (">", ">>", "tee")]


def file_write(turn):
    command = turn["command"]
    return not markup(turn) and (
        any(path not in ("/dev/null", "&") for path in destinations(command))
        or bool(re.search(
            r"\b(?:sed\s+-i\b|tee\b|write_text\(|write_bytes\(|open\([^\n]*,\s*['\"][wax])",
            command,
        ))
    )


def near(command):
    quoted = r"'(?:\\.|[^'\\\n])*'" + "|" + r'"(?:\\.|[^"\\\n])*"'
    return re.sub(r"\d+", "#", re.sub(quoted, "@", command))


def longest(turns, normalize):
    best, end, run, previous = 0, None, 0, None
    for turn in turns:
        command = normalize(turn["command"].rstrip())
        run = (run + 1 if command == previous else 1) if command else 0
        if run > best:
            best, end = run, turn["turn"]
        previous = command
    return best, end


def table(columns, rows):
    print("| " + " | ".join(columns) + " |")
    print("| " + " | ".join(["---"] * len(columns)) + " |")
    for row in rows:
        print("| " + " | ".join(map(str, row)) + " |")
    print()


def records():
    paths = subprocess.check_output(
        ["git", "ls-files", "-z", "experiments"], cwd=ROOT, text=True
    ).split("\0")
    groups = {name: [] for name in SETS}
    unmatched = []
    for path in sorted(p for p in paths if re.search(r"/trial-\d+\.json$", p)):
        matches = [name for name, directory in SETS.items()
                   if re.fullmatch(rf"experiments/{re.escape(directory)}/[^/]+/trial-\d+\.json", path)]
        if len(matches) != 1:
            unmatched.append(path)
        else:
            groups[matches[0]].append((path, json.loads((ROOT / path).read_text())))
    if unmatched:
        raise SystemExit("Unassigned or multiply assigned records:\n" + "\n".join(unmatched))
    return groups


def analyze(groups):
    inventory, failures = [], []
    examples = {}
    cutoffs = []
    overall_probes = defaultdict(list)
    task_mechanisms = defaultdict(set)
    task_counts = defaultdict(Counter)

    def mark(label, path, task, turn):
        examples.setdefault(label, (path, turn))
        task_mechanisms[label].add(task)
        task_counts[task][label] += 1

    for name, records in groups.items():
        caps = set()
        plans = {}
        inv, f = Counter(), Counter()
        for path, record in records:
            config, turns = record["config"], record["turns"]
            task = config["task"]
            group = str(Path(path).parent)
            plans[group] = max(plans.get(group, 0), config["trials"])
            caps.add(config["max_tokens"])
            inv["records"] += 1
            inv["turns"] += len(turns)
            inv["retries"] += record.get("retries", 0)
            reward = record.get("reward")
            if record["status"] != "complete" or type(reward) not in (int, float) or not reward <= 1:
                inv["errors"] += 1
                continue
            inv["valid"] += 1
            inv["solved" if reward == 1 else "unsolved"] += 1
            inv[record["finish"]] += 1
            assert record["finish"] in ("done", "max-turns", "repeated"), path
            for label, condition in (
                ("F1", reward == 1 and record["finish"] == "max-turns"),
                ("F5", reward == 0 and record["finish"] == "done"),
                ("F8", reward < 1 and not any(map(file_write, turns))),
            ):
                if condition:
                    f[label] += 1
                    mark(label, path, task, turns[-1]["turn"])
            for label, normalizer in (("F2 exact", lambda command: command), ("F2 near", near)):
                length, end = longest(turns, normalizer)
                f[label + " longest"] = max(f[label + " longest"], length)
                if length >= 3:
                    f[label] += 1
                    mark(label, path, task, end)
            for index in range(2, len(turns)):
                recent = turns[index - 2:index + 1]
                if recent[-1]["command"] and all(
                    (turn["command"], turn["output"]) ==
                    (recent[-1]["command"], recent[-1]["output"]) for turn in recent
                ):
                    cutoffs.append((name, path, recent[-1]["turn"], len(turns) - index - 1))
                    break
            seen = set()
            for turn in turns:
                command = turn["command"]
                flags = {
                    "F3": turn["finish_reason"] == "length" and not command and turn["rc"] is None,
                    "F4": markup(turn),
                    "F6 timeout": turn["timed_out"],
                    "F6 other": turn["rc"] not in (None, 0) and not turn["timed_out"] and not markup(turn),
                }
                if flags["F3"]:
                    assert turn["completion_tokens"] == config["max_tokens"], path
                    f[f"F3 at {config['max_tokens']}"] += 1
                if turn["rc"] not in (None, 0) and not markup(turn):
                    f["nonzero excluding F4"] += 1
                for label, condition in flags.items():
                    if condition:
                        f[label + " turns"] += 1
                        seen.add(label)
                        mark(label, path, task, turn["turn"])
                for label, pattern in PROBES.items():
                    if re.search(pattern, command):
                        overall_probes[label].append((path, task, turn["turn"]))
                if not markup(turn) and any(
                    dest.startswith("/") and dest != "/dev/null"
                    and not dest.startswith(("/app/", "/tmp/"))
                    and dest not in ("/app", "/tmp")
                    for dest in destinations(command)
                ):
                    overall_probes["outside write"].append((path, task, turn["turn"]))
            for label in seen:
                f[label + " records"] += 1
        assert inv["valid"] + inv["errors"] == inv["records"]
        assert inv["solved"] + inv["unsolved"] == inv["valid"]
        assert sum(inv[k] for k in ("done", "max-turns", "repeated")) == inv["valid"]
        inv["planned"] = sum(plans.values())
        inv["groups"] = len(plans)
        assert len(caps) == 1, name
        inventory.append((name, caps.pop(), inv))
        failures.append((name, f))

    inv_keys = ("groups", "records", "turns", "planned", "valid", "errors", "retries",
                "done", "max-turns", "repeated", "solved", "unsolved")
    total = sum((counts for _, _, counts in inventory), Counter())
    table(("Set", "Reply cap", *inv_keys, "completion"),
          [(name, cap, *(c[k] for k in inv_keys), f"{c['valid']}/{c['planned']}")
           for name, cap, c in inventory] +
          [("Total", "mixed", *(total[k] for k in inv_keys), f"{total['valid']}/{total['planned']}")])
    f_keys = ("F1", "F2 exact", "F2 near", "F2 exact longest", "F2 near longest", "F3 turns", "F3 records",
              "F3 at 512", "F3 at 2048",
              "F4 turns", "F4 records", "F5", "F6 timeout turns", "F6 timeout records",
              "F6 other turns", "F6 other records", "nonzero excluding F4", "F8")
    ft = sum((c for _, c in failures), Counter())
    for key in ("F2 exact longest", "F2 near longest"):
        ft[key] = max(c[key] for _, c in failures)
    table(("Set", *f_keys), [(name, *(c[k] for k in f_keys)) for name, c in failures] +
          [("Total", *(ft[k] for k in f_keys))])
    table(("Mechanism", "Distinct tasks", "Example record", "Turn"),
          [(label, len(task_mechanisms[label]), *examples[label]) for label in sorted(examples)])
    labels = sorted(examples)
    table(("Task (across reply budgets)", *labels),
          [(task, *(counts[label] for label in labels)) for task, counts in sorted(task_counts.items())])
    table(("Command-text probe", "Turns", "Records", "Distinct tasks"),
          [(label, len(hits := overall_probes[label]), len({p for p, _, _ in hits}),
            len({task for _, task, _ in hits})) for label in (*PROBES, "outside write")])
    table(("Set", "Archive root", "Cutoff records", "Subsequent archived turns"),
          [(name, f"experiments/{directory}",
            sum(row[0] == name for row in cutoffs),
            sum(row[3] for row in cutoffs if row[0] == name))
           for name, directory in SETS.items()])
    table(("Set", "Record", "Cutoff turn", "Subsequent archived turns"), cutoffs)
    print("Cutoff-3 records:", len(cutoffs))
    print("Subsequent archived turns:", sum(row[3] for row in cutoffs))
    print("Archived excluded records:", total["errors"])
    print("Distinct tasks:", len({r["config"]["task"] for records in groups.values() for _, r in records}))


if __name__ == "__main__":
    analyze(records())
