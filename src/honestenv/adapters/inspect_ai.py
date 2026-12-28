"""Read-only Inspect AI `.eval` adapter (stdlib zipfile fallback)."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any, Iterator

import zlib

from .reward_values import reward_kind_and_numeric
from .types import RewardRecord

LOG_SCHEMA_VERSION = 2
HEADER_JSON = "header.json"
SUMMARIES_JSON = "summaries.json"
SAMPLES_DIR = "samples"
_SAMPLE_MONOLITH_RE = re.compile(r"^samples/(.+)_epoch_(\d+)\.json$")
_SAMPLE_SHELL_RE = re.compile(r"^samples/(.+)_epoch_(\d+)/sample\.json$")


class InspectEvalError(ValueError):
    """Corrupt or unreadable Inspect AI eval log."""


def _read_zip_json(zf: zipfile.ZipFile, name: str) -> Any:
    try:
        with zf.open(name) as handle:
            raw = handle.read()
    except KeyError as exc:
        raise InspectEvalError(f"missing required zip member {name}") from exc
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError) as exc:
        raise InspectEvalError(f"corrupt zip member {name}: {exc}") from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InspectEvalError(f"corrupt JSON in zip member {name}: {exc}") from exc


def _score_value(scores: Any) -> Any:
    if not isinstance(scores, dict):
        return scores
    for _key, item in scores.items():
        if isinstance(item, dict) and "value" in item:
            return item["value"]
        if isinstance(item, (int, float, str)):
            return item
    return scores


def _sample_from_dict(data: dict[str, Any], *, source: str) -> RewardRecord:
    sample_id = str(data.get("id", "unknown"))
    epoch = int(data.get("epoch", 1) or 1)
    prompt_id = str(data.get("metadata", {}).get("prompt_id") or sample_id)
    scores = data.get("scores")
    raw = _score_value(scores)
    kind, numeric, keys = reward_kind_and_numeric(raw)
    limits = data.get("limits") or []
    truncated = any(
        isinstance(item, dict) and str(item.get("type", "")).lower() in ("max_tokens", "truncation")
        for item in (limits if isinstance(limits, list) else [])
    )
    status = str(data.get("status") or "").lower()
    timed_out = "timeout" in status or truncated
    extra: dict[str, Any] = {}
    if scores is not None:
        extra["scores"] = scores
    error = data.get("error")
    error_text = ""
    if isinstance(error, dict):
        error_text = str(error.get("message") or error.get("type") or error)
    elif isinstance(error, str):
        error_text = error
    extra["inspect_status"] = status
    if status == "timeout":
        extra["inspect_infra_timeout"] = True
    elif status not in ("success", "completed", "ok", ""):
        infra_markers = (
            "sampleerror",
            "model api",
            "rate limit exceeded",
            "max_tokens",
            "connection error",
            "connection refused",
            "connection reset",
        )
        if any(marker in status for marker in infra_markers) or any(
            marker in error_text.lower() for marker in infra_markers
        ):
            extra["inspect_infra_timeout"] = True
    if extra.get("inspect_infra_timeout") and error_text:
        extra["log_snippet"] = error_text[:2000]
    return RewardRecord(
        source=source,
        adapter="inspect",
        prompt_id=prompt_id,
        sample_id=f"{sample_id}@epoch{epoch}",
        reward_raw=raw,
        reward_numeric=numeric,
        reward_keys=keys,
        reward_kind=kind,
        truncated=truncated,
        timed_out=timed_out,
        extra=extra,
    )


def _list_sample_members(names: list[str]) -> list[str]:
    monoliths = [n for n in names if _SAMPLE_MONOLITH_RE.match(n)]
    shells = [n for n in names if _SAMPLE_SHELL_RE.match(n)]
    return sorted(set(monoliths + shells))


def _read_eval_zip_fallback(eval_path: Path) -> list[RewardRecord]:
    eval_path = eval_path.resolve()
    try:
        zf = zipfile.ZipFile(eval_path, "r")
    except (OSError, zipfile.BadZipFile) as exc:
        raise InspectEvalError(f"not a readable .eval zip: {eval_path}: {exc}") from exc
    with zf:
        if HEADER_JSON not in zf.namelist():
            raise InspectEvalError(f"missing {HEADER_JSON} in {eval_path}")
        header = _read_zip_json(zf, HEADER_JSON)
        if not isinstance(header, dict):
            raise InspectEvalError(f"{HEADER_JSON} must be a JSON object")
        version = header.get("version")
        if version is not None and int(version) not in (2, 3):
            raise InspectEvalError(f"unsupported eval log version {version} in {eval_path}")
        records: list[RewardRecord] = []
        for member in _list_sample_members(zf.namelist()):
            try:
                payload = _read_zip_json(zf, member)
            except InspectEvalError:
                raise
            if not isinstance(payload, dict):
                raise InspectEvalError(f"sample member {member} is not a JSON object")
            records.append(_sample_from_dict(payload, source=f"{eval_path}:{member}"))
        if not records and SUMMARIES_JSON in zf.namelist():
            summaries = _read_zip_json(zf, SUMMARIES_JSON)
            if isinstance(summaries, list):
                for index, item in enumerate(summaries):
                    if isinstance(item, dict):
                        records.append(
                            _sample_from_dict(item, source=f"{eval_path}:summaries[{index}]")
                        )
        return records


def _read_eval_with_inspect_ai(eval_path: Path) -> list[RewardRecord]:
    from inspect_ai.log import read_eval_log

    log = read_eval_log(
        eval_path,
        exclude_fields={"messages", "events", "store", "attachments", "logging"},
    )
    records: list[RewardRecord] = []
    samples = log.samples or []
    for sample in samples:
        data = sample.model_dump(mode="json")
        records.append(_sample_from_dict(data, source=f"{eval_path}:sample:{data.get('id')}"))
    return records


def read_inspect_eval(eval_path: Path) -> list[RewardRecord]:
    """Load reward records from an Inspect AI `.eval` file."""
    eval_path = eval_path.resolve()
    if not eval_path.is_file():
        raise InspectEvalError(f"eval file not found: {eval_path}")
    if eval_path.suffix != ".eval":
        raise InspectEvalError(f"expected .eval file, got {eval_path}")
    try:
        return _read_eval_with_inspect_ai(eval_path)
    except ImportError:
        return _read_eval_zip_fallback(eval_path)
    except InspectEvalError:
        raise
    except Exception:
        # Partial or test fixtures may not validate full EvalLog; stdlib reader still gates rewards.
        return _read_eval_zip_fallback(eval_path)


def looks_like_inspect(path: Path) -> bool:
    if path.is_file() and path.suffix == ".eval":
        return True
    if path.is_dir():
        return any(child.suffix == ".eval" for child in path.iterdir() if child.is_file())
    return False


def discover_inspect_evals(path: Path) -> list[Path]:
    path = path.resolve()
    if path.is_file() and path.suffix == ".eval":
        return [path]
    if path.is_dir():
        return sorted(child for child in path.rglob("*.eval") if child.is_file())
    return []