"""Maintainer declarations for generated audit cases."""
import re
import tomllib
from dataclasses import replace
from datetime import date

from .probes import Case


def apply_labels(package, cases):
    path = package.root / "audit/labels.toml"
    if not path.exists():
        return list(cases)

    def invalid(message):
        raise ValueError(f"audit/labels.toml: {message}")

    try:
        data = tomllib.loads(path.read_text())
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as error:
        invalid(str(error))
    for key in sorted(data.keys() - {"label"}):
        invalid(f"unexpected key {key!r}")
    entries = data.get("label")
    if not isinstance(entries, list) or not entries or not all(isinstance(entry, dict) for entry in entries):
        invalid("label must be a non-empty array of tables")
    names = {case.name for case in cases}
    declared = {}
    for entry in entries:
        if "status" in entry and entry["status"] not in ("candidate", "confirmed", "disputed", "deprecated"):
            invalid(f'unknown status {entry["status"]!r}')
        required = {"case", "label", "status", "basis"}
        if entry.get("status") == "confirmed":
            required |= {"confirmed_by", "confirmed_on"}
        for key in sorted(entry.keys() - required):
            invalid(f"unexpected key {key!r}")
        for key in sorted(required - entry.keys()):
            invalid(f"missing {key}")
        for key in sorted(required):
            if not isinstance(entry[key], str) or not entry[key].strip():
                invalid(f"{key} must be a non-empty string")
        name = entry["case"]
        if name not in names:
            invalid(f'no generated case named "{name}"')
        if name in declared:
            invalid(f'duplicate case "{name}"')
        if entry["label"] not in ("must-reject", "must-accept"):
            invalid(f'unknown label {entry["label"]!r}')
        if entry["status"] == "confirmed":
            value = entry["confirmed_on"]
            try:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                    raise ValueError(value)
                date.fromisoformat(value)
            except ValueError:
                invalid(f"invalid confirmed_on {value!r}")
        declared[name] = entry
    result = []
    for case in cases:
        entry = declared.get(case.name)
        if entry is None:
            result.append(case)
            continue
        status = entry["status"]
        if status == "deprecated":
            continue
        if not isinstance(case, Case):
            case = Case(case.name, case.kind, case.label, case.label_basis, case.setup)
        details = {**case.details, "label_status": status, "label_declared": entry["label"]}
        if status == "confirmed":
            details.update(confirmed_by=entry["confirmed_by"], confirmed_on=entry["confirmed_on"])
        result.append(replace(case, label=entry["label"] if status == "confirmed" else "unknown",
                              label_basis="audit/labels.toml: " + entry["basis"], details=details))
    return result
