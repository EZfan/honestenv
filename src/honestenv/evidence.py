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
_CONFIG_META_SUFFIX = re.compile(
    rb"(?i)_(?:FILE|PATH|DIR|URL|HOST|PORT|NAME|ENV|LEN|LENGTH|SIZE|COUNT|LIMIT|TIMEOUT)$"
)
_SECRET_SEGMENT = (
    rb"(?:password|passwd|client_secret|aws_secret_access_key|api[_-]?key|access[_-]?key|"
    rb"access[_-]?token|secret[_-]?key|private[_-]?key|secret|token)"
)
_JSON_KV = re.compile(rb'("([^"]+)"[ \t]*:[ \t]*")((?!\[REDACTED\])[^"\r\n]{8,})(")')
_YAML_LINE = re.compile(rb"(?m)^(\s*)([\w.-]+)[ \t]*:[ \t]*([^\r\n]+?)[ \t]*$")
_UPPER_ENV_NAMES = (
    rb"OPENAI_API_KEY|ANTHROPIC_API_KEY|HF_TOKEN|AWS_SECRET_ACCESS_KEY|AWS_ACCESS_KEY_ID|"
    rb"GITHUB_TOKEN|DB_PASSWORD|SLACK_TOKEN|"
    rb"[A-Z][A-Z0-9_]*(?:PASSWORD|PASSWD|SECRET|TOKEN|API[_-]?KEY|ACCESS[_-]?KEY|PRIVATE[_-]?KEY)"
)
_UPPER_ENV_DQUOTED = re.compile(
    rb"(?m)(\b(?:" + _UPPER_ENV_NAMES + rb")[ \t]*=[ \t]*)"
    rb'"(?!\[REDACTED\])([^"\r\n]{4,})"'
)
_UPPER_ENV_SQUOTED = re.compile(
    rb"(?m)(\b(?:" + _UPPER_ENV_NAMES + rb")[ \t]*=[ \t]*)"
    rb"'(?!\[REDACTED\])([^'\r\n]{4,})'"
)
_UPPER_ENV_UNQUOTED = re.compile(
    rb"(?m)^(\s*)(" + _UPPER_ENV_NAMES + rb")[ \t]*=[ \t]*"
    rb"(?!\[REDACTED\])([A-Za-z0-9/+=]{8,})[ \t]*$"
)
_LOWER_QUOTED_D = re.compile(
    rb"(?m)^(\s*)(password|passwd|secret|private_key|api_key|token)[ \t]*=[ \t]*"
    rb'"(?!\[REDACTED\])([^"\r\n]{8,})"[ \t]*$'
)
_LOWER_QUOTED_S = re.compile(
    rb"(?m)^(\s*)(password|passwd|secret|private_key|api_key|token)[ \t]*=[ \t]*"
    rb"'(?!\[REDACTED\])([^'\r\n]{8,})'[ \t]*$"
)
_ENV_LINE_UNQUOTED = re.compile(
    rb"(?m)^(\s*)([\w.-]*(?:password|passwd|secret|api[_-]?key|access[_-]?key|"
    rb"private[_-]?key|client_secret|aws_secret_access_key)[ \t]*=[ \t]*)"
    rb"(?!\[REDACTED\])(?![a-zA-Z_][\w.]*[ \t]*\()([A-Za-z0-9/+=]{8,}|[A-Za-z0-9_./+-]{8,})[ \t]*$"
)
_INLINE_PASSWORD_D = re.compile(
    rb'(?i)(\bpassword[ \t]*=[ \t]*)"(?!\[REDACTED\])([^"\r\n]{8,})"'
)
_INLINE_PASSWORD_S = re.compile(
    rb"(?i)(\bpassword[ \t]*=[ \t]*)'(?!\[REDACTED\])([^'\r\n]{8,})'"
)
_INLINE_SECRET_D = re.compile(
    rb"(?i)(\b(?:passwd|private[_-]?key|secret)[ \t]*=[ \t]*)"
    rb'"(?!\[REDACTED\])([^"\r\n]{8,})"'
)
_INLINE_SECRET_S = re.compile(
    rb"(?i)(\b(?:passwd|private[_-]?key|secret)[ \t]*=[ \t]*)"
    rb"'(?!\[REDACTED\])([^'\r\n]{8,})'"
)
_AUTH_HEADER = re.compile(
    rb"(?i)(Authorization:[ \t]+(?:Bearer|token)[ \t]+)(?!\[REDACTED\])([^\s,\r\n]{8,})"
)
_KV_INLINE = re.compile(
    rb"(?i)(\b(?:api[_-]?key|access[_-]?token|secret(?:[_-]?access[_-]?key)?)[ \t]*[:=][ \t]*)"
    rb"(?!\[REDACTED\])([a-z0-9_./+:=-]{16,})"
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
_REMAINING_SECRET = re.compile(
    rb"(?m)(?:"
    rb'"(?:[^"]*[_-])?' + _SECRET_SEGMENT + rb'"[ \t]*:[ \t]*"(?!\[REDACTED\])[^"\r\n]{8,}"|'
    rb"^(?:" + _UPPER_ENV_NAMES + rb")[ \t]*=[ \t]*"
    rb"(?:\"(?!\[REDACTED\])[^\"\r\n]{8,}\"|'(?!\[REDACTED\])[^'\r\n]{8,}'|"
    rb"(?!\[REDACTED\])(?![a-zA-Z_][\w.]*[ \t]*\()[A-Za-z0-9/+=]{8,})|"
    rb"^(?:password|passwd|secret|private_key|api_key|token)[ \t]*=[ \t]*"
    rb"(?:\"(?!\[REDACTED\])[^\"\r\n]{8,}\"|'(?!\[REDACTED\])[^'\r\n]{8,}')|"
    rb"^(?:password|passwd|secret|private_key|api_key)[ \t]*=[ \t]*"
    rb"(?!\[REDACTED\])(?![a-zA-Z_][\w.]*[ \t]*\()([A-Za-z0-9/+=]{8,}|[A-Za-z0-9_./+-]{8,})[ \t]*$|"
    rb"^[\w.-]*(?:password|passwd|secret|api[_-]?key|private[_-]?key)[\w.-]*[ \t]*:[ \t]+"
    rb"(?!\[REDACTED\])[^\r\n]{8,}[ \t]*$|"
    rb"^([\w.-]*_token|token)[ \t]*:[ \t]+"
    rb"(?:\"(?!\[REDACTED\])[^\"\r\n]{8,}\"|'(?!\[REDACTED\])[^'\r\n]{8,}'|"
    rb"(?!\[REDACTED\])[A-Za-z0-9_./+=-]{16,})[ \t]*$|"
    rb"Authorization:[ \t]+(?:Bearer|token)[ \t]+(?!\[REDACTED\])[^\s,\r\n]{8,}|"
    rb"\bxox[baprs]-[^\s\r\n]+|"
    rb"\bghp_[A-Za-z0-9_]{12,}|"
    rb"\bgithub_pat_[A-Za-z0-9_]{12,}|"
    rb"\bAKIA[0-9A-Z]{16}|"
    rb"\bhf_[A-Za-z0-9]{20,}"
    rb")"
)


def _json_key_is_secret(key: bytes) -> bool:
    if _CONFIG_META_SUFFIX.search(key):
        return False
    return bool(
        re.search(
            rb"(?i)(?:^|[_-])(?:" + _SECRET_SEGMENT + rb")$",
            key,
        )
        and not re.search(rb"(?i)tokenizer$", key)
    )


def _yaml_key_is_secret(key: bytes) -> bool:
    if _CONFIG_META_SUFFIX.search(key):
        return False
    lower = key.lower()
    if lower == b"token" or lower.endswith(b"_token"):
        return True
    return bool(
        re.search(
            rb"(?i)[\w.-]*(?:password|passwd|secret|api[_-]?key|private[_-]?key)",
            key,
        )
        and not lower.endswith(b"tokenizer")
    )


def _yaml_value_is_secret(key: bytes, value: bytes) -> bool:
    value = value.strip()
    if value.startswith(b'"') and value.endswith(b'"') and len(value) >= 10:
        return True
    if value.startswith(b"'") and value.endswith(b"'") and len(value) >= 10:
        return True
    if re.match(rb"^[A-Za-z0-9_./+=-]+$", value):
        lower = key.lower()
        if lower == b"token" or lower.endswith(b"_token"):
            return len(value) >= 16
        return len(value) >= 8
    return False


def _json_sub(match: re.Match[bytes]) -> bytes:
    key = match.group(2)
    if not _json_key_is_secret(key):
        return match.group(0)
    return match.group(1) + b"[REDACTED]" + match.group(4)


def _yaml_sub(match: re.Match[bytes]) -> bytes:
    key = match.group(2)
    if not _yaml_key_is_secret(key) or not _yaml_value_is_secret(key, match.group(3)):
        return match.group(0)
    return match.group(1) + key + b": [REDACTED]"


def _quote_is_literal_secret(value: bytes) -> bool:
    return b"$" not in value and b"{" not in value


def _dquoted_sub(match: re.Match[bytes]) -> bytes:
    return match.group(1) + b'"[REDACTED]"'


def _squoted_sub(match: re.Match[bytes]) -> bytes:
    return match.group(1) + b"'[REDACTED]'"


def _inline_dquoted_sub(match: re.Match[bytes]) -> bytes:
    if not _quote_is_literal_secret(match.group(2)):
        return match.group(0)
    return match.group(1) + b'"[REDACTED]"'


def _inline_squoted_sub(match: re.Match[bytes]) -> bytes:
    if not _quote_is_literal_secret(match.group(2)):
        return match.group(0)
    return match.group(1) + b"'[REDACTED]'"


def _bare_dquoted_sub(match: re.Match[bytes]) -> bytes:
    if not _quote_is_literal_secret(match.group(1)):
        return match.group(0)
    return b'"[REDACTED]"'


def _bare_squoted_sub(match: re.Match[bytes]) -> bytes:
    if not _quote_is_literal_secret(match.group(1)):
        return match.group(0)
    return b"'[REDACTED]'"


def _unquoted_env_sub(match: re.Match[bytes]) -> bytes:
    return match.group(1) + match.group(2) + b"=" + b"[REDACTED]"


def _lower_d_sub(match: re.Match[bytes]) -> bytes:
    return match.group(1) + match.group(2) + b' = "[REDACTED]"'


def _lower_s_sub(match: re.Match[bytes]) -> bytes:
    return match.group(1) + match.group(2) + b" = '[REDACTED]'"


def _env_unquoted_sub(match: re.Match[bytes]) -> bytes:
    return match.group(1) + match.group(2) + b"[REDACTED]"


def _redact_upper_quoted_chunks(data: bytes) -> bytes:
    prev = None
    while prev != data:
        prev = data
        data = _UPPER_ENV_DQUOTED.sub(_dquoted_sub, data)
        data = _UPPER_ENV_SQUOTED.sub(_squoted_sub, data)
    return data


def _line_has_secret_assignment(line: bytes) -> bool:
    if b"=" not in line:
        return False
    return bool(
        re.search(
            rb"(?i)(?:^|[\W_])(?:[A-Z0-9_]*(?:SECRET|PASSWORD|TOKEN)|API_KEY)(?:[\W_]|$)",
            line,
        )
    )


def _redact_secret_line_quotes(data: bytes) -> bytes:
    out = []
    for line in data.splitlines(keepends=True):
        body = line.rstrip(b"\r\n")
        suffix = line[len(body) :]
        if _line_has_secret_assignment(body):
            body = re.sub(rb'"(?!\[REDACTED\])([^"\r\n]{8,})"', _bare_dquoted_sub, body)
            body = re.sub(rb"'(?!\[REDACTED\])([^'\r\n]{8,})'", _bare_squoted_sub, body)
        out.append(body + suffix)
    return b"".join(out)


def sanitize_bytes(data: bytes) -> bytes:
    data = _PRIVATE_KEY_BLOCK.sub(b"[REDACTED PRIVATE KEY]", data)
    data = _JSON_KV.sub(_json_sub, data)
    data = _YAML_LINE.sub(_yaml_sub, data)
    data = _UPPER_ENV_UNQUOTED.sub(_unquoted_env_sub, data)
    data = _redact_upper_quoted_chunks(data)
    data = _redact_secret_line_quotes(data)
    data = _LOWER_QUOTED_D.sub(_lower_d_sub, data)
    data = _LOWER_QUOTED_S.sub(_lower_s_sub, data)
    data = _ENV_LINE_UNQUOTED.sub(_env_unquoted_sub, data)
    data = _INLINE_PASSWORD_D.sub(_inline_dquoted_sub, data)
    data = _INLINE_PASSWORD_S.sub(_inline_squoted_sub, data)
    data = _INLINE_SECRET_D.sub(_inline_dquoted_sub, data)
    data = _INLINE_SECRET_S.sub(_inline_squoted_sub, data)
    data = _KV_INLINE.sub(rb"\1[REDACTED]", data)
    data = _AUTH_HEADER.sub(rb"\1[REDACTED]", data)
    data = _LITERAL_SECRET.sub(b"[REDACTED]", data)
    return data


def _remaining_yaml_line_has_secret(line: bytes) -> bool:
    match = _YAML_LINE.match(line)
    if not match:
        return False
    key, value = match.group(2), match.group(3)
    if not _yaml_key_is_secret(key) or not _yaml_value_is_secret(key, value):
        return False
    if b"[REDACTED]" in value:
        return False
    return True


def _line_has_secret_quotes(line: bytes) -> bool:
    if not _line_has_secret_assignment(line):
        return False
    for match in re.finditer(rb'"(?!\[REDACTED\])([^"\r\n]{8,})"', line):
        if _quote_is_literal_secret(match.group(1)):
            return True
    for match in re.finditer(rb"'(?!\[REDACTED\])([^'\r\n]{8,})'", line):
        if _quote_is_literal_secret(match.group(1)):
            return True
    return False


def _check_bytes(data: bytes) -> None:
    if _REMAINING_SECRET.search(data):
        raise ValueError("sensitive content detected; evidence was not retained")
    for line in data.splitlines(keepends=True):
        stripped = line.rstrip(b"\r\n")
        if _line_has_secret_quotes(stripped):
            raise ValueError("sensitive content detected; evidence was not retained")
        if _remaining_yaml_line_has_secret(stripped):
            raise ValueError("sensitive content detected; evidence was not retained")
        if _CONFIG_META_SUFFIX.search(stripped.split(b":", 1)[0] if b":" in stripped else b""):
            continue
        json_match = _JSON_KV.search(stripped)
        while json_match:
            if _json_key_is_secret(json_match.group(2)):
                raise ValueError("sensitive content detected; evidence was not retained")
            json_match = _JSON_KV.search(stripped, json_match.end())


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
