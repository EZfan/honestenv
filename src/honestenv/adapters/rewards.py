"""Grouped JSON/JSONL rewards file adapter."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator

from .reward_values import reward_kind_and_numeric
from .types import RewardRecord


def _record_from_obj(obj: dict[str, Any], *, source: str, line: int | None) -> RewardRecord | None:
    prompt = obj.get("prompt_id") or obj.get("task_id") or obj.get("instance_id") or obj.get("group_id")
    sample = obj.get("sample_id") or obj.get("trial_id") or obj.get("run_id") or prompt
    if not prompt or not sample:
        return None
    raw = obj.get("reward", obj.get("score", obj.get("rewards")))
    kind, numeric, keys = reward_kind_and_numeric(raw)
    return RewardRecord(
        source=f"{source}:{line}" if line is not None else source,
        adapter="rewards",
        prompt_id=str(prompt),
        sample_id=str(sample),
        reward_raw=raw,
        reward_numeric=numeric,
        reward_keys=keys,
        reward_kind=kind,
        truncated=bool(obj.get("truncated")),
        timed_out=bool(obj.get("timed_out") or obj.get("timeout")),
        unsubmitted=bool(obj.get("unsubmitted") or obj.get("missing_submission")),
        output_hash=str(obj["output_hash"]) if obj.get("output_hash") else None,
        extra={"line": line} if line is not None else {},
    )


def iter_rewards_file(path: Path) -> list[RewardRecord]:
    path = path.resolve()
    text = path.read_text(encoding="utf-8")
    records: list[RewardRecord] = []
    if path.suffix == ".jsonl":
        for lineno, line in enumerate(text.splitlines(), start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except ValueError:
                records.append(
                    RewardRecord(
                        source=f"{path}:{lineno}",
                        adapter="rewards",
                        prompt_id=f"line-{lineno}",
                        sample_id=f"line-{lineno}",
                        reward_raw=line,
                        reward_kind="unparseable",
                    )
                )
                continue
            if isinstance(obj, dict):
                rec = _record_from_obj(obj, source=str(path), line=lineno)
                if rec:
                    records.append(rec)
        return records
    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise ValueError(f"invalid rewards JSON at {path}: {exc}") from exc
    if isinstance(payload, list):
        for index, item in enumerate(payload):
            if isinstance(item, dict):
                rec = _record_from_obj(item, source=str(path), line=index + 1)
                if rec:
                    records.append(rec)
        return records
    if isinstance(payload, dict):
        groups = payload.get("groups") or payload.get("prompts")
        if isinstance(groups, list):
            for index, group in enumerate(groups):
                if not isinstance(group, dict):
                    continue
                prompt = group.get("prompt_id") or group.get("task_id") or f"group-{index}"
                samples = group.get("samples") or group.get("rewards") or []
                if isinstance(samples, list):
                    for sidx, item in enumerate(samples):
                        if isinstance(item, dict):
                            merged = {**item, "prompt_id": prompt, "sample_id": item.get("sample_id", f"{prompt}-{sidx}")}
                            rec = _record_from_obj(merged, source=str(path), line=None)
                            if rec:
                                records.append(rec)
            return records
        rec = _record_from_obj(payload, source=str(path), line=None)
        if rec:
            return [rec]
    raise ValueError(f"unrecognized rewards JSON structure at {path}")


def looks_like_rewards(path: Path) -> bool:
    if path.is_file() and path.suffix in {".json", ".jsonl"}:
        name = path.name.lower()
        return "reward" in name or path.suffix == ".jsonl"
    return False