"""Retain an explicitly selected Harbor task and replay one case."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import __version__
from .case_schema import BinaryProfile, Case, Report, Run, record_reward
from .package import load
from .harbor_cli import read_reward

_SENSITIVE_NAME = re.compile(
    r"(?i)(^|/)(id_rsa|id_ed25519|id_ecdsa|id_dsa)($|\.)|\.(pem|p12|pfx)$"
)
_CREDENTIAL_FILENAMES = frozenset({
    ".env", ".env.local", "credentials.json", "secrets.txt", "server.key", "private_key.txt",
})
_PRIVATE_KEY_BLOCK = re.compile(
    rb"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----.*?-----END (?:[A-Z ]+ )?PRIVATE KEY-----",
    re.DOTALL,
)
_JSON_KV = re.compile(
    rb'(?i)("(?:api[_-]?key|access[_-]?token|secret(?:[_-]?access[_-]?key)?)"\s*:\s*")([^"]{8,})(")'
)
_QUOTED_PROVIDER = re.compile(
    rb'(?i)\b(OPENAI_API_KEY|ANTHROPIC_API_KEY|HF_TOKEN|AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY)\s*=\s*"([^"]{8,})"'
)
_SINGLE_QUOTED_PROVIDER = re.compile(
    rb"(?i)\b(OPENAI_API_KEY|ANTHROPIC_API_KEY|HF_TOKEN)\s*=\s*'([^']{8,})'"
)
_ENV_ASSIGN = re.compile(
    rb"(?i)(\b(?:OPENAI_API_KEY|ANTHROPIC_API_KEY|HF_TOKEN|AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY|GITHUB_TOKEN)\s*=\s*)[^\s\"']{8,}"
)
_KV_ASSIGN = re.compile(
    rb"(?i)(\b(?:api[_-]?key|access[_-]?token|secret(?:[_-]?access[_-]?key)?)\s*[:=]\s*[\"']?)[a-z0-9_./+:=-]{16,}"
)
_PASSWORD_ASSIGN = re.compile(rb"(?i)(\bpassword\s*=\s*)[\"']?[^\s\"']{8,}")
_SECRET_QUOTED = re.compile(rb"(?i)(\bsecret\s*=\s*)[\"'][^\"']{8,}[\"']")
_LITERAL_SECRET = re.compile(
    rb"(?i)(?:"
    rb"\bBearer\s+[A-Za-z0-9._~+/-]{20,}\b|"
    rb"\bghp_[A-Za-z0-9_]{20,}\b|"
    rb"\bghp-[A-Za-z0-9_-]{12,}\b|"
    rb"\bgithub_pat_[A-Za-z0-9_]{20,}\b|"
    rb"\b(?:sk|github_pat)-[A-Za-z0-9_-]{12,}\b|"
    rb"\bAKIA[0-9A-Z]{16}\b"
    rb")"
)
_REMAINING_SECRET = re.compile(
    rb"(?i)(?:"
    rb"\bghp_[A-Za-z0-9_]{20,}|"
    rb"\bgithub_pat_[A-Za-z0-9_]{20,}|"
    rb"\bAKIA[0-9A-Z]{16}|"
    rb"\"api[_-]?key\"\s*:\s*\"[a-z0-9_./+:=-]{12,}\"|"
    rb"\b(?:OPENAI|ANTHROPIC|HF)[_\w]*(?:API)?[_-]?KEY\s*=\s*[\"']?[a-z0-9_./+:=-]{12,}"
    rb")"
)


def sanitize_bytes(data: bytes) -> bytes:
    data = _PRIVATE_KEY_BLOCK.sub(b"[REDACTED PRIVATE KEY]", data)
    data = _JSON_KV.sub(rb"\1[REDACTED]\3", data)
    data = _QUOTED_PROVIDER.sub(lambda m: m.group(1) + b'="[REDACTED]"', data)
    data = _SINGLE_QUOTED_PROVIDER.sub(lambda m: m.group(1) + b"='[REDACTED]'", data)
    data = _ENV_ASSIGN.sub(rb"\1[REDACTED]", data)
    data = _KV_ASSIGN.sub(rb"\1[REDACTED]", data)
    data = _PASSWORD_ASSIGN.sub(rb"\1[REDACTED]", data)
    data = _SECRET_QUOTED.sub(rb"\1[REDACTED]", data)
    data = _LITERAL_SECRET.sub(b"[REDACTED]", data)
    return data


def _credential_filename(name: str) -> bool:
    lowered = name.lower()
    if lowered in _CREDENTIAL_FILENAMES:
        return True
    return lowered.startswith(".env.") or lowered.endswith(".env.local")


def _wipe_credential_file(path: Path) -> None:
    if path.suffix.lower() == ".json":
        path.write_bytes(b"{}\n")
    else:
        path.write_bytes(b"# redacted by honestenv\n")


def _check_bytes(data: bytes) -> None:
    if _REMAINING_SECRET.search(data):
        raise ValueError("sensitive content detected; evidence was not retained")


def sanitize_tree(root: Path) -> None:
    load(root)
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if _credential_filename(path.name):
            _wipe_credential_file(path)
            continue
        if _SENSITIVE_NAME.search(path.name):
            raise ValueError("sensitive filename detected; evidence was not retained")
        original = path.read_bytes()
        sanitized = sanitize_bytes(original)
        if sanitized != original:
            path.write_bytes(sanitized)
        _check_bytes(path.read_bytes())


def _check_tree(root: Path) -> None:
    load(root)
    for path in root.rglob("*"):
        if _SENSITIVE_NAME.search(path.name):
            raise ValueError("sensitive filename detected; evidence was not retained")
        if path.is_file():
            _check_bytes(sanitize_bytes(path.read_bytes()))


def _trial(jobs: Path) -> dict:
    paths = list(jobs.glob("*/*/result.json"))
    if len(paths) != 1:
        return {}
    try:
        result = json.loads(paths[0].read_text(encoding="utf-8"))
        return result if isinstance(result, dict) else {}
    except (OSError, ValueError, UnicodeError):
        return {}


def run_case(task: Path, destination: Path, *, agent: str, expected: str,
             confirmed_defect: bool = False) -> bool:
    """Execute one explicit task and retain failing or confirmed-defect runs."""
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    if agent not in ("oracle", "nop") or expected not in ("must_pass", "must_fail", "unknown"):
        raise ValueError("unsupported agent or expected label")
    load(task)
    if destination.resolve().is_relative_to(task.resolve()):
        raise ValueError("evidence destination must be outside the task")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".honestenv-evidence-", dir=destination.parent) as staging:
        stage = Path(staging)
        snapshot = stage / "task"
        shutil.copytree(task, snapshot, symlinks=True)
        sanitize_tree(snapshot)
        digest = load(snapshot).content_hash
        spec = snapshot / "task.toml"
        spec_digest = hashlib.sha256(spec.read_bytes()).hexdigest()
        case = Case("case", "1", "task", digest, "task/task.toml", spec_digest,
                    ("task",), expected, "caller-provided")
        profile = BinaryProfile("binary-v1", 1, 0)
        with tempfile.TemporaryDirectory(prefix="honestenv-jobs-") as jobs:
            command = ["harbor", "run", "-p", str(snapshot), "-a", agent, "-e", "docker", "--jobs-dir", jobs, "--yes"]
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            trial = _trial(Path(jobs))
        if load(snapshot).content_hash != digest:
            raise ValueError("task snapshot changed during execution")
        try:
            version = subprocess.run(["harbor", "--version"], capture_output=True, text=True, check=False)
            harbor_version = version.stdout.strip() if version.returncode == 0 else "unknown"
        except OSError:
            harbor_version = "unknown"
        harbor_version = harbor_version or "unknown"
        if result.returncode:
            recorded = record_reward(case, profile, trial, harbor_version=harbor_version,
                                     honestenv_version=__version__)
            run = Run(case, profile, "execution_error", None, recorded.reward_raw, False,
                      "harbor_nonzero_exit", harbor_version, __version__, ("stdout.txt", "stderr.txt"))
        else:
            run = record_reward(case, profile, trial, harbor_version=harbor_version,
                                honestenv_version=__version__, evidence_refs=("stdout.txt", "stderr.txt"))
        failed = run.run_status != "graded" or (expected != "unknown" and run.conclusion != {"must_pass": "pass", "must_fail": "fail"}[expected])
        if not failed and not confirmed_defect:
            return False
        for name, content in (("stdout.txt", result.stdout), ("stderr.txt", result.stderr)):
            (stage / name).write_bytes(sanitize_bytes(content.encode()))
        report = Report((run,)).to_json()
        (stage / "report.json").write_bytes(sanitize_bytes(report.encode()))
        (stage / "replay.json").write_text(json.dumps({"version": 1, "agent": agent, "task_hash": digest}) + "\n")
        os.rename(stage, destination)
    return True


def replay(pack: Path) -> int:
    """Replay the bundled task without consulting its original location."""
    metadata = json.loads((pack / "replay.json").read_text(encoding="utf-8"))
    if set(metadata) != {"version", "agent", "task_hash"} or metadata["version"] != 1 or metadata["agent"] not in ("oracle", "nop"):
        raise ValueError("invalid replay metadata")
    task = pack / "task"
    _check_tree(task)
    if load(task).content_hash != metadata["task_hash"]:
        raise ValueError("task snapshot changed")
    with tempfile.TemporaryDirectory(prefix="honestenv-replay-") as jobs:
        result = subprocess.run(["harbor", "run", "-p", str(task.resolve()), "-a", metadata["agent"],
                                 "-e", "docker", "--jobs-dir", jobs, "--yes"], check=False)
        reward = read_reward(Path(jobs))
        print(f"Replay reward: {reward}")
        return result.returncode if result.returncode else (0 if reward is not None else 1)