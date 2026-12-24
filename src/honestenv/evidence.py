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

_SENSITIVE_BINARY_NAME = re.compile(
    r"(?i)(^|/)(id_rsa|id_ed25519|id_ecdsa|id_dsa)($|\.)|\.(pem|p12|pfx)$"
)
_NEVER_WIPE_EXTENSIONS = frozenset({
    ".7z", ".zip", ".tar", ".gz", ".bz2", ".xz", ".bin", ".py", ".sh", ".c",
    ".lean", ".patch", ".jar", ".whl", ".egg", ".so", ".o", ".a", ".cpp", ".h",
    ".hpp", ".rs", ".go", ".java", ".class", ".wasm", ".deb", ".rpm", ".md",
})
_CREDENTIAL_WIPE_EXTENSIONS = frozenset({
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".txt", ".env",
})
_CREDENTIAL_NAME = re.compile(
    r"(?i)(?:^|[/_.-])(?:credentials|credential|secrets|secret|tokens|private[_-]?key)"
    r"(?:[/_.-]|$)|server\.key|\.key$"
)
_PRIVATE_KEY_BLOCK = re.compile(
    rb"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----.*?-----END (?:[A-Z ]+ )?PRIVATE KEY-----",
    re.DOTALL,
)
_JSON_SECRET_KEY = (
    rb"(?:[^\"]*[_-])?(?:password|passwd|client_secret|aws_secret_access_key|"
    rb"api[_-]?key|access[_-]?key|access[_-]?token|secret[_-]?key|private[_-]?key|secret|token)"
)
_JSON_SECRET_KV = re.compile(
    rb'(?i)("' + _JSON_SECRET_KEY + rb'"\s*:\s*")([^"]{8,})(")'
)
_YAML_SECRET_KV = re.compile(
    rb"(?im)^(\s*)([\w.-]*(?:password|passwd|secret|api[_-]?key|private[_-]?key)[\w.-]*)\s*:\s+"
    rb"(?!\[REDACTED\])(\S.{7,})\s*$"
)
_UPPER_ENV_SECRET = re.compile(
    rb"(?m)^(\s*)(OPENAI_API_KEY|ANTHROPIC_API_KEY|HF_TOKEN|AWS_SECRET_ACCESS_KEY|"
    rb"AWS_ACCESS_KEY_ID|GITHUB_TOKEN|DB_PASSWORD|SLACK_TOKEN|"
    rb"[A-Z][A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API[_-]?KEY|ACCESS[_-]?KEY|"
    rb"PRIVATE[_-]?KEY))\s*=\s*"
    rb"(?:([\"'])([^\"']{8,})\3|(?![a-zA-Z_][\w.]*\s*\()([^\s\"'()+*/=]{8,}))\s*$"
)
_LOWER_QUOTED_ASSIGN = re.compile(
    rb"(?im)^(\s*)(password|passwd|secret|private_key|api_key|token)\s*=\s*"
    rb"(['\"])([^\"']{8,})\3\s*$"
)
_ENV_SECRET_ASSIGN = re.compile(
    rb"(?im)^(\s*)([\w.-]*(?:password|passwd|secret|api[_-]?key|access[_-]?key|"
    rb"private[_-]?key|client_secret|aws_secret_access_key)\s*=\s*)"
    rb"(['\"]?)(?![a-zA-Z_][\w.]*\s*\()([^\s#\"'()+*/=]{8,})\3\s*$"
)
_INLINE_SECRET_ASSIGN = re.compile(
    rb"(?i)(\b(?:password|passwd|private[_-]?key|secret)\s*=\s*)(['\"])([^\2]{8,})\2"
)
_AUTH_HEADER = re.compile(
    rb"(?i)(Authorization:\s*(?:Bearer|token)\s+)([^\s,\r\n]{8,})"
)
_KV_INLINE = re.compile(
    rb"(?i)(\b(?:api[_-]?key|access[_-]?token|secret(?:[_-]?access[_-]?key)?)\s*[:=]\s*[\"']?)"
    rb"([a-z0-9_./+:=-]{16,})"
)
_LITERAL_SECRET = re.compile(
    rb"(?:"
    rb"\bghp_[A-Za-z0-9_]{20,}\b|"
    rb"\bgithub_pat_[A-Za-z0-9_]{20,}\b|"
    rb"\bsk-[A-Za-z0-9_-]{12,}\b|"
    rb"\bAKIA[0-9A-Z]{16}\b|"
    rb"\bxox[baprs]-[A-Za-z0-9-]{8,}\b|"
    rb"\bhf_[A-Za-z0-9]{20,}\b"
    rb")"
)
_REDACTED_PLACEHOLDER = re.compile(rb"\[REDACTED(?: PRIVATE KEY)?\]")
_REMAINING_SECRET = re.compile(
    rb"(?m)(?:"
    rb'"(?:[^"]*[_-])?(?:password|passwd|client_secret|aws_secret_access_key|'
    rb"api[_-]?key|access[_-]?key|access[_-]?token|secret[_-]?key|private[_-]?key|secret|token)"
    rb'"\s*:\s*"(?!\[REDACTED\])[^"]{8,}"|'
    rb"^(?:OPENAI_API_KEY|ANTHROPIC_API_KEY|HF_TOKEN|AWS_SECRET_ACCESS_KEY|GITHUB_TOKEN|"
    rb"DB_PASSWORD|SLACK_TOKEN|[A-Z][A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API[_-]?KEY|"
    rb"ACCESS[_-]?KEY|PRIVATE[_-]?KEY))\s*=\s*"
    rb"(?:\"(?!\[REDACTED\])[^\"]{8,}\"|'(?!\[REDACTED\])[^']{8,}'|"
    rb"(?![a-zA-Z_][\w.]*\s*\()[^\s\"'()+*/=]{8,})|"
    rb"^(?:password|passwd|secret|private_key|api_key|token)\s*=\s*"
    rb"(?:\"(?!\[REDACTED\])[^\"]{8,}\"|'(?!\[REDACTED\])[^']{8,}')|"
    rb"^(?:password|passwd|secret|private_key|api_key)\s*=\s*"
    rb"(?!\[REDACTED\])(?![a-zA-Z_][\w.]*\s*\()[^\s\"'()+*/=]{8,}\s*$|"
    rb"^[\w.-]*(?:password|passwd|secret|api[_-]?key|private[_-]?key)[\w.-]*\s*:\s+"
    rb"(?!\[REDACTED\])\S.{7,}\s*$|"
    rb"Authorization:\s*(?:Bearer|token)\s+(?!\[REDACTED\])\S{8,}|"
    rb"\bxox[baprs]-\S+|"
    rb"\bghp_[A-Za-z0-9_]{12,}|"
    rb"\bgithub_pat_[A-Za-z0-9_]{12,}|"
    rb"\bAKIA[0-9A-Z]{16}|"
    rb"\bhf_[A-Za-z0-9]{20,}"
    rb")"
)


def _upper_env_sub(match: re.Match[bytes]) -> bytes:
    prefix = match.group(1) + match.group(2) + b"="
    quote = match.group(3)
    if quote:
        return prefix + quote + b"[REDACTED]" + quote
    return prefix + b"[REDACTED]"


def _lower_quoted_sub(match: re.Match[bytes]) -> bytes:
    quote = match.group(3)
    return match.group(1) + match.group(2) + b" = " + quote + b"[REDACTED]" + quote


def _env_line_sub(match: re.Match[bytes]) -> bytes:
    quote = match.group(3) or b""
    if quote:
        return match.group(1) + match.group(2) + quote + b"[REDACTED]" + quote
    return match.group(1) + match.group(2) + b"[REDACTED]"


def _inline_sub(match: re.Match[bytes]) -> bytes:
    quote = match.group(2)
    return match.group(1) + quote + b"[REDACTED]" + quote


def sanitize_bytes(data: bytes) -> bytes:
    data = _PRIVATE_KEY_BLOCK.sub(b"[REDACTED PRIVATE KEY]", data)
    data = _JSON_SECRET_KV.sub(rb"\1[REDACTED]\3", data)
    data = _YAML_SECRET_KV.sub(lambda m: m.group(1) + m.group(2) + b": [REDACTED]", data)
    data = _UPPER_ENV_SECRET.sub(_upper_env_sub, data)
    data = _LOWER_QUOTED_ASSIGN.sub(_lower_quoted_sub, data)
    data = _ENV_SECRET_ASSIGN.sub(_env_line_sub, data)
    data = _INLINE_SECRET_ASSIGN.sub(_inline_sub, data)
    data = _KV_INLINE.sub(rb"\1[REDACTED]", data)
    data = _AUTH_HEADER.sub(rb"\1[REDACTED]", data)
    data = _LITERAL_SECRET.sub(b"[REDACTED]", data)
    return data


def _check_bytes(data: bytes) -> None:
    scrubbed = _REDACTED_PLACEHOLDER.sub(b"", data)
    if _REMAINING_SECRET.search(scrubbed):
        raise ValueError("sensitive content detected; evidence was not retained")


def _credential_filename(path: Path) -> bool:
    suffix = path.suffix.lower()
    if suffix in _NEVER_WIPE_EXTENSIONS:
        return False
    name = path.name
    if name.startswith(".env"):
        return True
    if suffix == ".key":
        return True
    if not _CREDENTIAL_NAME.search(name):
        return False
    if suffix in _CREDENTIAL_WIPE_EXTENSIONS:
        return True
    return suffix == ""


def _reject_filename(path: Path) -> bool:
    return bool(_SENSITIVE_BINARY_NAME.search(path.name))


def _wipe_credential_file(path: Path) -> None:
    if path.suffix.lower() == ".json":
        path.write_bytes(b"{}\n")
    else:
        path.write_bytes(b"# redacted by honestenv\n")


def sanitize_tree(root: Path) -> None:
    load(root)
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if _reject_filename(path):
            raise ValueError("sensitive filename detected; evidence was not retained")
        if _credential_filename(path):
            _wipe_credential_file(path)
            continue
        original = path.read_bytes()
        sanitized = sanitize_bytes(original)
        if sanitized != original:
            path.write_bytes(sanitized)
        _check_bytes(path.read_bytes())


def _check_tree(root: Path) -> None:
    load(root)
    for path in root.rglob("*"):
        if _reject_filename(path):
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
