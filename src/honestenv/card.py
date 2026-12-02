"""Collect recorded quality facts for a frozen pack."""
import hashlib
import json
from pathlib import Path

from . import __version__
from .factory import _read_lineage
from .freeze import _read


def _load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def _audit(path, tasks):
    state = _load(path)
    if not isinstance(state, dict) or not all(isinstance(state.get(key), dict) for key in ("identity", "results")):
        raise ValueError(f"{path}: expected identity and results objects")
    identity = state["identity"]
    results = state["results"]
    if any(not isinstance(result, dict) for result in results.values()):
        raise ValueError(f"{path}: results entries must be objects")
    summary = state.get("summary", {})
    if not isinstance(summary, dict):
        raise ValueError(f"{path}: summary must be an object")
    task_hashes = identity.get("tasks")
    if not isinstance(task_hashes, dict) or any(not isinstance(name, str) or not isinstance(digest, str)
                                                for name, digest in task_hashes.items()):
        raise ValueError(f"{path}: identity.tasks must be an object mapping paths to hashes")
    tier = identity.get("tier")
    if not isinstance(tier, str) or not tier.strip():
        raise ValueError(f"{path}: identity.tier must be a non-empty string")
    counts = dict(planned=len(results), completed=0, passed=0, defects=0, errors=0,
                  skipped=0, generation_failed=0, unsupported=None)
    for result in results.values():
        status = result.get("status")
        if status == "checked":
            counts["completed"] += 1
            counts["passed"] += result.get("passed") is True
            counts["defects"] += result.get("passed") is False
        elif status in ("error", "timeout"):
            counts["errors"] += 1
        elif status == "budget-skipped":
            counts["skipped"] += 1
        elif status == "generation-failed":
            counts["generation_failed"] += 1
        else:
            raise ValueError(f"{path}: unknown audit status {status!r}")
    covered = sorted(tasks & {Path(name).name for name in task_hashes})
    return dict(tier=tier, tool_version=identity.get("version"),
                plan_version=identity.get("plan_version"), profile=identity.get("profile"),
                pack_tasks_covered=covered, pack_tasks=len(tasks), counts=counts,
                complete=state.get("complete"), cases=summary.get("cases"),
                kill_rate=summary.get("kill_rate"),
                false_rejection_rate=summary.get("false_rejection_rate"))


def _trials(path, tasks):
    report = _load(path)
    if not isinstance(report, dict) or not isinstance(report.get("tasks"), list):
        raise ValueError(f"{path}: expected a calibration report with a tasks list")
    for row in report["tasks"]:
        if (not isinstance(row, dict) or not isinstance(row.get("task"), str)
                or "planned" not in row or (row["planned"] is not None and type(row["planned"]) is not int)
                or type(row.get("valid")) is not int or type(row.get("solved")) is not int):
            raise ValueError(f"{path}: trial rows must carry task, planned, valid and solved")
    rows = [{key: row.get(key) for key in ("task", "planned", "valid", "solved", "solve_rate")}
            for row in report["tasks"] if row["task"] in tasks]
    return dict(tasks=len(rows), planned=sum(row["planned"] for row in rows if row["planned"] is not None),
                valid=sum(row["valid"] for row in rows), solved=sum(row["solved"] for row in rows), rows=rows)


def _notes(path):
    data = _load(path)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a notes object")
    fields = ("known_limitations", "approved_exceptions", "review_record", "re_review_triggers")
    unknown = sorted(data.keys() - set(fields))
    if unknown:
        raise ValueError(f"{path}: unknown notes key {unknown[0]!r}")
    notes = {}
    for key in fields:
        value = data.get(key)
        if key in data and (not isinstance(value, list) or
                            any(not isinstance(item, str) or not item.strip() for item in value)):
            raise ValueError(f"{path}: {key} must be a list of non-empty strings")
        notes[key] = value
    return notes


def _missing(value, path=""):
    if value is None:
        yield path
    elif isinstance(value, dict):
        for key, child in value.items():
            if key == "reason" and value.get("rate") is not None:
                continue
            yield from _missing(child, f"{path}.{key}" if path else key)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from _missing(child, f"{path}.{index}")


def build_card(pack_dir, *, purpose, audits=(), trials=None, notes=None):
    root = Path(pack_dir)
    if not (root / "FREEZE.json").is_file():
        raise ValueError(f"{root}: not frozen")
    frozen = _read(root)
    tasks = set(frozen["tasks"])
    exposure = splits = license_record = None
    if (root / "lineage.json").exists():
        lineage = _read_lineage(root)
        entries = lineage["exposure_log"]
        exposure = dict(count=len(entries), entries=entries)
        splits = dict(tasks=len(lineage["tasks"]), train=0, eval=0, families={})
        for task in lineage["tasks"]:
            split = task["split"]
            splits[split] += 1
            family = splits["families"].setdefault(task["family_id"], dict(train=0, eval=0))
            family[split] += 1
    for name in ("LICENSE", "LICENSE.md", "LICENSE.txt"):
        path = root / name
        if path.is_file():
            license_record = dict(file=name, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
            break
    audit_records = {}
    for path in audits:
        entry = _audit(path, tasks)
        tier = key = entry["tier"]
        suffix = 2
        while key in audit_records:
            key = f"{tier}-{suffix}"
            suffix += 1
        audit_records[key] = entry
    card = dict(schema=1, tool_version=__version__, pack=root.name, purpose=purpose,
                source=frozen.get("generator"), version=frozen.get("version"),
                frozen_on=frozen.get("frozen_on"), frozen_with=frozen.get("honestenv_version"),
                revisions=len(frozen["revisions"]), retracted=[item["id"] for item in frozen["retracted"]],
                exposure=exposure, license=license_record, splits=splits,
                quality_profile=frozen.get("quality_profile"), audits=audit_records,
                trials=_trials(trials, tasks) if trials is not None else None,
                notes=_notes(notes) if notes is not None else None)
    card["missing"] = sorted(_missing(card))
    return card


def render_markdown(card):
    def row(columns):
        return "| " + " | ".join("null" if column is None else str(column).replace("|", "\\|").replace("\n", " ")
                                 for column in columns) + " |"

    def rate(value):
        return value.get("rate") if isinstance(value, dict) else value

    columns = ["Tier", "Pack tasks covered", "Planned", "Completed", "Passed", "Defects", "Errors",
               "Skipped", "Generation failed", "Kill rate", "False rejection rate"]
    lines = [f"# {card['pack']} {card['version']} ({card['purpose']})", "",
             row(columns), row(["---"] * len(columns))]
    for key, entry in card["audits"].items():
        counts = entry["counts"]
        coverage = f"{len(entry['pack_tasks_covered'])}/{entry['pack_tasks']}"
        lines.append(row([key, coverage, *[counts[name] for name in
                     ("planned", "completed", "passed", "defects", "errors", "skipped", "generation_failed")],
                     rate(entry["kill_rate"]), rate(entry["false_rejection_rate"])]))
    trials = card["trials"]
    exposure = card["exposure"]
    if trials is None:
        trial_line = "Trials: not recorded."
    elif any(row["planned"] is None for row in trials["rows"]):
        trial_line = (f"Trials: {trials['tasks']} tasks, {trials['valid']} valid, "
                      f"{trials['planned']} planned (plan not recorded for every task), {trials['solved']} solved.")
    else:
        trial_line = f"Trials: {trials['tasks']} tasks, {trials['valid']}/{trials['planned']} valid/planned, {trials['solved']} solved."
    lines += ["", trial_line,
              "Exposure: not recorded." if exposure is None else f"Exposure: {exposure['count']} entries.",
              "Missing fields: " + (", ".join(card["missing"]) or "none") + "."]
    return "\n".join(lines) + "\n"
