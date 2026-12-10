import json
import math
from collections import Counter
from pathlib import Path

from . import __version__


CONFIG_KEYS = (
    "model", "max_turns", "max_tokens", "temperature", "seed",
    "prompt_version", "pack_version", "task_digest",
)
ERROR_CLASSES = (
    ("timeout", ("timed out", "timeoutexpired")),
    ("docker", ("docker", "daemon", "no such container", "image")),
    ("model-service", ("connection", "refused", "http", "status code")),
    ("cleanup", ("cleanup",)),
)
VALID_CLASSES = ("solved", "unsolved")


def estimate(n, c, k):
    if k > n:
        return None, None
    denominator = math.comb(n, k)
    return (denominator - math.comb(n - c, k)) / denominator, math.comb(c, k) / denominator


def error_class(error):
    message = str(error).lower()
    for name, patterns in ERROR_CLASSES:
        if any(pattern in message for pattern in patterns):
            return name
    return "other"


def screening(record, classification):
    turns = record.get("turns")
    missing = []
    if not isinstance(turns, list) or not all(isinstance(turn, dict) for turn in turns):
        turns = []
        missing.extend(("finish_reason", "command"))
    else:
        for field in ("finish_reason", "command"):
            if any(field not in turn or not isinstance(turn[field], str) for turn in turns):
                missing.append(field)
    length = any(turn.get("finish_reason") == "length" for turn in turns)
    commands = [command.rstrip() if isinstance(command := turn.get("command"), str) else command
                for turn in turns]
    repeated_at = next((i for i in range(2, len(commands))
                        if isinstance(commands[i], str) and commands[i].strip()
                        and commands[i] == commands[i - 1] == commands[i - 2]), None)
    repeated = repeated_at is not None or record.get("finish") == "repeated"
    markup = any(isinstance(command, str) and command.lstrip().startswith(("<tool_call>", "<function="))
                 for command in commands)
    if classification == "solved":
        outcome = "solved"
    elif classification != "unsolved":
        outcome = "unavailable"
    elif length:
        outcome = "length-truncation"
    elif repeated:
        outcome = "repeated-command"
    elif markup:
        outcome = "tool-markup"
    elif missing:
        outcome = "missing-evidence"
    else:
        outcome = "other-unsolved"
    return {
        "outcome": outcome,
        "length_truncation": True if length else None if "finish_reason" in missing else False,
        "repeated_command": True if repeated else None if "command" in missing else False,
        "tool_markup": True if markup else None if "command" in missing else False,
        "missing_evidence": missing,
    }


def read_trial(path):
    record = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or not isinstance(record.get("config"), dict) or "status" not in record:
        raise ValueError(f"{path}: record requires config and status")
    reward = record.get("reward")
    status = record["status"]
    if status == "complete" and type(reward) in (int, float) and reward == 1.0:
        classification = "solved"
    elif status == "complete" and type(reward) in (int, float) and reward < 1.0:
        classification = "unsolved"
    elif status == "complete" and reward is None:
        classification = "missing-reward"
    else:
        classification = "invalid"
    retries = record.get("retries", 0)
    if type(retries) is not int or retries < 0:
        raise ValueError(f"{path}: retries must be a non-negative integer")
    if "trials" in record["config"]:
        planned = record["config"]["trials"]
        if type(planned) is not int or planned < 1:
            raise ValueError(f"{path}: config.trials must be a positive integer")
    tokens = record.get("totokens", {})
    trial = {
        "file": path.name,
        "class": classification,
        "screening": screening(record, classification),
        "reward": reward,
        "finish": record.get("finish"),
        "turns": len(record.get("turns", [])),
        "tokens": {key: tokens.get(key, 0) for key in ("prompt", "completion")},
        "wall_s": record.get("wall_s", 0),
        "verify_rc": record.get("verify_rc"),
        "retries": retries,
    }
    if classification == "invalid":
        trial["error_class"] = error_class(record.get("error", ""))
    return record["config"], status, trial


def summarize_task(directory, ks, price_in, price_out):
    paths = sorted(directory.glob("trial-*.json"))
    if not paths:
        raise ValueError(f"{directory}: no trial-*.json records")
    config, statuses, trials = None, [], []
    planned = []
    for path in paths:
        new_config, status, trial = read_trial(path)
        if config is None:
            config = new_config
        keys = sorted((config.keys() | new_config.keys()) - {"trials", "task"})
        differences = [
            f"{key}: {config.get(key)!r} != {new_config.get(key)!r}"
            for key in keys
            if key not in config or key not in new_config or config[key] != new_config[key]
        ]
        if differences:
            raise ValueError(f"{path}: trial config differs: " + "; ".join(differences))
        if new_config.get("trials") is not None:
            planned.append(new_config["trials"])
        statuses.append(status)
        trials.append(trial)

    valid = [trial for trial in trials if trial["class"] in VALID_CLASSES]
    n = len(valid)
    c = sum(trial["class"] == "solved" for trial in valid)
    estimates = {str(k): estimate(n, c, k) for k in ks}
    tokens = {key: sum(t["tokens"][key] for t in trials) for key in ("prompt", "completion")}
    finish = {key: sum((t["finish"] or "none") == key for t in valid)
              for key in ("done", "max-turns", "repeated", "none")}
    errors = dict(sorted(Counter(t.get("error_class", t["class"]) for t in trials
                                 if t["class"] not in VALID_CLASSES).items()))
    leads = []
    if n >= 3 and c == n:
        leads.append("all-solved: Every valid trial solved the task.")
    if n >= 3 and c == 0:
        leads.append("none-solved: No valid trial solved the task.")
    if errors:
        counts = ", ".join(f"{key}: {value}" for key, value in errors.items())
        leads.append(f"invalid-trials: Records excluded from estimates ({counts}).")
    if finish["repeated"]:
        leads.append("repeated-commands: A valid trial stopped after repeated commands.")
    if finish["max-turns"]:
        leads.append("turn-limit: A valid trial reached the turn limit.")
    if any(status == "complete" and t["verify_rc"] not in (None, 0)
           for status, t in zip(statuses, trials)):
        leads.append("verifier-nonzero: A complete trial has a nonzero verifier return code.")
    if n < max(ks):
        leads.append("few-trials: Too few valid trials for the largest requested k.")
    planned = max(planned, default=None)
    if planned is None:
        leads.append(f"coverage-insufficient: Planned count unknown (valid trials: {n}).")
    elif n < planned:
        leads.append(f"coverage-insufficient: Fewer valid trials than planned ({n}/{planned}).")
    return {
        "task": directory.name,
        "config": {**{key: config.get(key) for key in CONFIG_KEYS},
                   **{key: config[key] for key in ("screening", "stop_after_identical") if key in config}},
        "planned": planned,
        "valid": n,
        "solved": c,
        "solve_rate": c / n if n else None,
        "completion_rate": n / planned if planned is not None else None,
        "retries": sum(t["retries"] for t in trials),
        "pass_at_k": {key: value[0] for key, value in estimates.items()},
        "pass_pow_k": {key: value[1] for key, value in estimates.items()},
        "wall_s": {"total": sum(t["wall_s"] for t in valid),
                   "max": max((t["wall_s"] for t in valid), default=0)},
        "tokens": tokens,
        "cost_usd": (tokens["prompt"] * price_in + tokens["completion"] * price_out) / 1_000_000
        if price_in is not None and price_out is not None else None,
        "finish": finish,
        "error_classes": errors,
        "screening_outcomes": dict(sorted(Counter(t["screening"]["outcome"] for t in trials).items())),
        "review_leads": leads,
        "trials": trials,
    }


def summarize(directories, *, ks=(1, 5), price_in=None, price_out=None):
    ks = list(ks)
    if not ks or any(type(k) is not int or k < 1 for k in ks):
        raise ValueError("ks must be integers of at least 1")
    if len(set(ks)) != len(ks):
        raise ValueError("ks must not repeat")
    for price in (price_in, price_out):
        if price is not None and (not math.isfinite(price) or price < 0):
            raise ValueError("Prices must be finite and nonnegative")
    tasks = []
    for directory in directories:
        directory = Path(directory)
        if not directory.is_dir():
            raise ValueError(f"{directory}: not a directory")
        try:
            tasks.append(summarize_task(directory, ks, price_in, price_out))
        except (TypeError, AttributeError) as error:
            raise ValueError(f"{directory}: malformed trial record: {error}") from error
    if not tasks:
        raise ValueError("At least one record directory is required")
    valid = [t for t in tasks if t["valid"]]
    planned_tasks = [t for t in tasks if t["planned"] is not None]
    planned_trials = sum(t["planned"] for t in planned_tasks)
    valid_trials = sum(t["valid"] for t in planned_tasks)
    return {
        "tool_version": __version__,
        "ks": ks,
        "price_in": price_in,
        "price_out": price_out,
        "tasks": tasks,
        "summary": {
            "tasks": len(tasks),
            "planned_trials": planned_trials,
            "valid_trials": valid_trials,
            "completion_rate": valid_trials / planned_trials if planned_trials else None,
            "retries": sum(t["retries"] for t in tasks),
            "tasks_with_retries": sorted(t["task"] for t in tasks if t["retries"] > 0),
            "tasks_with_valid_trials": len(valid),
            "mean_solve_rate": sum(t["solve_rate"] for t in valid) / len(valid) if valid else None,
            "all_solved": [t["task"] for t in valid if t["solved"] == t["valid"]],
            "none_solved": [t["task"] for t in valid if t["solved"] == 0],
            "tasks_with_invalid_trials": [t["task"] for t in tasks if t["error_classes"]],
        },
        "notes": [
            "Screening outcome precedence is solved, length truncation, repeated command, tool markup, then other unsolved; missing evidence is reported separately.",
            "The combinatorial pass@k and pass^k estimators assume independent trials.",
            "A reward other than 1.0 does not count as solved.",
            "Cost requires both prompt and completion token prices.",
            "A trial that uses up its budget without solving counts as unsolved; service, Docker and runner failures are invalid with an error class and excluded from model metrics.",
            "Retries count client-side retries of completion requests (at most 3 per request); a retried trial stays valid when it completes with a valid reward.",
            "The summary completion rate uses tasks with a positive planned count only; tasks without one are excluded from its planned and valid totals.",
        ],
    }


def render_markdown(report):
    def number(value):
        return "null" if value is None else f"{value:.6g}"

    def row(columns):
        return "| " + " | ".join(str(column).replace("|", "\\|").replace("\n", " ") for column in columns) + " |"

    ks = report["ks"]
    headings = ["Task", "Planned", "Valid", "Solved", "Solve rate", "Completion rate"]
    headings += [name for k in ks for name in (f"pass@{k}", f"pass^{k}")]
    headings += ["Wall s total", "Wall s max", "Prompt tokens", "Completion tokens", "Cost USD",
                 "Retries", "Errors", "Review leads"]
    lines = [row(headings), row(["---"] * len(headings))]
    for task in report["tasks"]:
        columns = [task["task"], number(task["planned"]), task["valid"], task["solved"], number(task["solve_rate"]),
                   number(task["completion_rate"])]
        columns += [number(task[key][str(k)]) for k in ks for key in ("pass_at_k", "pass_pow_k")]
        columns += [number(task["wall_s"][key]) for key in ("total", "max")]
        columns += [task["tokens"][key] for key in ("prompt", "completion")]
        columns += [number(task["cost_usd"]), task["retries"],
                    ", ".join(f"{key}: {value}" for key, value in task["error_classes"].items()),
                    ", ".join(lead.split(":", 1)[0] for lead in task["review_leads"])]
        lines.append(row(columns))
    lines.extend(["", "Screening outcomes", "", row(["Task", "Outcomes"]), row(["---", "---"])])
    for task in report["tasks"]:
        counts = ", ".join(f"{key}: {value}" for key, value in task["screening_outcomes"].items())
        lines.append(row([task["task"], counts]))
    return "\n".join(lines)
