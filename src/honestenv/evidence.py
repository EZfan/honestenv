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

_REDACTED = b"[REDACTED]"
_REDACTED_PEM = b"[REDACTED PRIVATE KEY]"
_CONFIG_KEY_SUFFIX = re.compile(
    rb"(?i)_(?:FILE|PATH|DIR|URL|HOST|PORT|NAME|ENV|COUNT|LEN|LENGTH|SIZE|LIMIT|TIMEOUT)$"
)
_CANONICAL_SECRET_KEYS = frozenset({
    b"password", b"passwd", b"secret", b"client_secret", b"secret_key",
    b"api_key", b"access_key", b"access_token", b"private_key",
    b"aws_secret_access_key", b"token",
})

_PATTERN_A = re.compile(
    rb"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----.*?-----END (?:[A-Z ]+ )?PRIVATE KEY-----",
    re.DOTALL,
)
_PATTERN_B = re.compile(
    rb"(?:"
    rb"\bghp_[A-Za-z0-9_]{20,}\b|"
    rb"\bgithub_pat_[A-Za-z0-9_]{20,}\b|"
    rb"\bsk-[A-Za-z0-9_-]{16,}\b|"
    rb"\bAKIA[0-9A-Z]{16}\b|"
    rb"\bxox[baprs]-[A-Za-z0-9-]{8,}\b|"
    rb"\bhf_[A-Za-z0-9]{20,}\b"
    rb")"
)
_PATTERN_C = re.compile(
    rb"(?i)(Authorization:[ \t]+(?:Bearer|token)[ \t]+)(?!\[REDACTED\])([^\s,\"'\r\n]{8,})"
)
_PATTERN_D = re.compile(
    rb'"([^"\\\r\n]+)"[ \t]*:[ \t]*"(?!\[REDACTED\])((?:[^"\\\r\n]|\\.){8,})"'
)
_PATTERN_E_HEAD = re.compile(
    rb"(?:^([ \t]*(?:export[ \t]+)?)|([(,][ \t]*))"
    rb"([A-Za-z_][\w.-]*)"
    rb"([ \t]*(?:=[ \t]*|:[ \t]+))"
)
_PATTERN_E_YAML = re.compile(
    rb"^([ \t]*)([A-Za-z_][\w.-]*)([ \t]*:[ \t]+)([^\r\n]*)$"
)


def _is_secret_key(ident: bytes) -> bool:
    if _CONFIG_KEY_SUFFIX.search(ident):
        return False
    normalized = ident.lower().replace(b"-", b"_")
    if normalized in _CANONICAL_SECRET_KEYS:
        return True
    parts = re.split(rb"[_-]", normalized)
    if not parts:
        return False
    for size in range(min(4, len(parts)), 0, -1):
        if b"_".join(parts[-size:]) in _CANONICAL_SECRET_KEYS:
            return True
    return False


def _token_yaml_key(key: bytes) -> bool:
    lower = key.lower()
    return lower == b"token" or lower.endswith(b"_token")


def _unquoted_min_len(key: bytes, yaml_colon: bool) -> int:
    if yaml_colon and _token_yaml_key(key):
        return 16
    return 8


def _value_already_redacted(text: bytes) -> bool:
    stripped = text.lstrip()
    return stripped.startswith(_REDACTED) or stripped.startswith(_REDACTED_PEM)


def _redact_assignment_value(key: bytes, text: bytes, yaml_colon: bool) -> tuple[bytes, bool]:
    if _value_already_redacted(text):
        return text, False
    rest = text.lstrip()
    lead = text[: len(text) - len(rest)]

    match = re.match(rb'"(?!\[REDACTED\])([^"\r\n$]{8,})"', rest)
    if match:
        out = b'"[REDACTED]"'
        tail = rest[match.end() :]
        while True:
            concat = re.match(rb'[ \t]*\+[ \t]*"(?!\[REDACTED\])([^"\r\n$]+)"', tail)
            if not concat:
                break
            out += b' + "[REDACTED]"'
            tail = tail[concat.end() :]
        return lead + out + tail, True

    match = re.match(rb"'(?!\[REDACTED\])([^'\r\n]{8,})'", rest)
    if match:
        return lead + b"'[REDACTED]'" + rest[match.end() :], True

    min_len = _unquoted_min_len(key, yaml_colon)
    match = re.match(
        rb"(?!\[REDACTED\])([A-Za-z0-9/+=._-]{" + str(min_len).encode() + rb",})"
        rb"(?=[ \t]*(?:#.*)?$)",
        rest,
    )
    if match:
        return lead + _REDACTED + rest[match.end() :], True
    return text, False


def _apply_pattern_e_line(line: bytes) -> bytes:
    yaml = _PATTERN_E_YAML.match(line)
    if yaml:
        key = yaml.group(2)
        if _is_secret_key(key):
            value = yaml.group(4)
            new_value, changed = _redact_assignment_value(key, value, yaml_colon=True)
            if changed:
                return yaml.group(1) + key + yaml.group(3) + new_value

    result = line
    while True:
        changed_any = False
        for match in _PATTERN_E_HEAD.finditer(result):
            key = match.group(3)
            op = match.group(4)
            if b":" in op and match.start() != 0:
                continue
            if not _is_secret_key(key):
                continue
            val_start = match.end()
            new_suffix, changed = _redact_assignment_value(
                key, result[val_start:], yaml_colon=b":" in op
            )
            if changed:
                result = result[:val_start] + new_suffix
                changed_any = True
                break
        if not changed_any:
            break
    return result


def _apply_pattern_e(data: bytes) -> bytes:
    lines = []
    for line in data.splitlines(keepends=True):
        body = line.rstrip(b"\r\n")
        suffix = line[len(body) :]
        lines.append(_apply_pattern_e_line(body) + suffix)
    return b"".join(lines)


def _apply_pattern_d(data: bytes) -> bytes:
    def repl(match: re.Match[bytes]) -> bytes:
        key = match.group(1)
        if not _is_secret_key(key):
            return match.group(0)
        return b'"' + key + b'": "[REDACTED]"'

    return _PATTERN_D.sub(repl, data)


def _sanitize_core(data: bytes) -> bytes:
    data = _PATTERN_A.sub(_REDACTED_PEM, data)
    data = _PATTERN_B.sub(_REDACTED, data)
    data = _PATTERN_C.sub(rb"\1" + _REDACTED, data)
    data = _apply_pattern_d(data)
    data = _apply_pattern_e(data)
    return data


def sanitize_bytes(data: bytes) -> bytes:
    return _sanitize_core(data)


def _assignment_value_is_secret(key: bytes, text: bytes, *, yaml_colon: bool) -> bool:
    rest = text.lstrip()
    if re.match(rb'"(?!\[REDACTED\])([^"\r\n$]{8,})"', rest):
        return True
    if re.match(rb"'(?!\[REDACTED\])([^'\r\n]{8,})'", rest):
        return True
    min_len = _unquoted_min_len(key, yaml_colon)
    return bool(
        re.match(
            rb"(?!\[REDACTED\])([A-Za-z0-9/+=._-]{" + str(min_len).encode() + rb",})"
            rb"(?=[ \t]*(?:#.*)?$)",
            rest,
        )
    )


def _check_bytes(data: bytes) -> None:
    if _PATTERN_A.search(data):
        raise ValueError("sensitive content detected; evidence was not retained")
    if _PATTERN_B.search(data):
        raise ValueError("sensitive content detected; evidence was not retained")
    for match in _PATTERN_C.finditer(data):
        if match.group(2) != _REDACTED:
            raise ValueError("sensitive content detected; evidence was not retained")
    for match in _PATTERN_D.finditer(data):
        if not _is_secret_key(match.group(1)):
            continue
        val = match.group(2)
        if val != _REDACTED:
            raise ValueError("sensitive content detected; evidence was not retained")
    for line in data.splitlines():
        stripped = line.rstrip(b"\r\n")
        yaml = _PATTERN_E_YAML.match(stripped)
        if yaml and _is_secret_key(yaml.group(2)):
            if not _value_already_redacted(yaml.group(4)) and _assignment_value_is_secret(
                yaml.group(2), yaml.group(4), yaml_colon=True
            ):
                raise ValueError("sensitive content detected; evidence was not retained")
        for match in _PATTERN_E_HEAD.finditer(stripped):
            key = match.group(3)
            op = match.group(4)
            if b":" in op and match.start() != 0:
                continue
            if not _is_secret_key(key):
                continue
            tail = stripped[match.end() :]
            if not _value_already_redacted(tail) and _assignment_value_is_secret(
                key, tail, yaml_colon=b":" in op
            ):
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
