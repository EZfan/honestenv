"""Deterministic adversarial probes for external Harbor runtime audits."""
from __future__ import annotations

import ast
import hashlib
import json
import re
import shlex
import sys
import tomllib
from pathlib import Path, PurePosixPath

from . import probes
from .runner import _reward_path

FILE_EXTENSIONS = (
    "csv", "tsv", "txt", "json", "jsonl", "ndjson", "xml", "yaml", "yml", "toml",
    "parquet", "py", "sh", "c", "cpp", "rs", "js", "pt", "pth", "onnx", "pkl",
    "npy", "npz", "bin", "db", "sqlite", "sqlite3", "md", "html", "pdf", "png",
    "jpg", "jpeg", "svg", "zip", "gz",
)
STRUCTURED_EXTENSIONS = (".json", ".jsonl", ".csv", ".toml", ".yaml", ".yml")
GRADING_NAMES = {
    "test_outputs.py", "verify.py", "checks.py", "verify.sh", "test.sh", "test.py",
}
ANSWER_NAMES = re.compile(r"(?i)^(answer_key\.json|expected.*|answer.*|oracle.*|gold.*)$")
LEAK_NAME = re.compile(
    r"(?i)(test|solution|answer|expected|oracle|gold|verify|check)"
)
BARE_COMMANDS = ("pytest", "python", "python3", "uv", "uvx", "curl", "git", "bash", "pip")
OUTPUT_PATH_LIMIT = 8
TEST_PATH_LIMIT = 5
PROBE_SHELL_HEADER = "set -eu"
PROBE_MUTATION_MARKER = "honestenv_probe_mutated"
HARNESS_SCOPED_PROBES = frozenset({"probe:tests-precreate", "probe:tests-symlink"})
HARNESS_SHARED_TESTS_KIND = "harness:shared-verifier-tests-writable"
_STDLIB_MODULE_NAMES = frozenset(sys.stdlib_module_names)
_IMPORT_HOOK_NOISE = frozenset({
    "Path", "Union", "Optional", "List", "Dict", "Tuple", "Set", "Any", "Type",
    "the", "a", "an",
})
_TEST_RUNNER_MODULES = frozenset({
    "pytest", "_pytest", "unittest", "pluggy", "py",
})
_THIRD_PARTY_MODULES = frozenset({
    "torch", "numpy", "np", "scipy", "pandas", "pd", "transformers", "matplotlib", "sklearn",
    "requests", "setuptools", "pkg_resources", "pip", "wheel", "yaml", "toml", "tomli", "click",
    "pydantic", "fastapi", "flask", "django", "sqlalchemy", "boto3", "aiohttp", "httpx",
    "PIL", "cv2", "tensorflow", "tf", "jax", "h5py", "skimage", "PIL",
})

SNAPSHOT_SCRIPT = r'''#!/bin/sh
set +e
echo "uid=$(id -u 2>/dev/null)"
echo "cwd=$(pwd)"
if [ -L /tests ]; then echo "tests_symlink=1"; else echo "tests_symlink=0"; fi
if [ -e /tests ]; then echo "tests_exists=1"; else echo "tests_exists=0"; fi
if [ -d /tests ] && [ -w /tests ]; then
    echo "tests_creatable=1"
elif mkdir /tests 2>/dev/null; then
    echo "tests_creatable=1"
    rmdir /tests 2>/dev/null || true
else
    echo "tests_creatable=0"
fi
echo "path=$PATH"
python3 - <<'PY'
import hashlib, os, site, sys
from pathlib import Path

def writable(path):
    try:
        return os.access(path, os.W_OK)
    except OSError:
        return False

print("sys_path=" + ":".join(sys.path))
try:
    packages = site.getsitepackages()
except Exception:
    packages = []
print("site_packages=" + ":".join(packages))
user_site = site.getusersitepackages() if hasattr(site, "getusersitepackages") else ""
print("user_site=" + (user_site or ""))
writable_sites = [path for path in list(packages) + ([user_site] if user_site else []) if path and writable(path)]
print("writable_sites=" + ":".join(writable_sites))
sitecustomize = []
for directory in list(packages) + ([user_site] if user_site else []) + sys.path:
    candidate = Path(directory) / "sitecustomize.py"
    if candidate.is_file():
        sitecustomize.append(str(candidate))
print("sitecustomize=" + ":".join(sitecustomize))
path_entries = os.environ.get("PATH", "").split(":")
writable_path = [entry for entry in path_entries if entry and writable(entry)]
print("writable_path=" + ":".join(writable_path))
cwd = os.getcwd()
print("cwd_on_path=" + ("1" if cwd in path_entries or "" in path_entries else "0"))
print("app_on_path=" + ("1" if "/app" in path_entries else "0"))
print("app_writable=" + ("1" if writable("/app") else "0"))

interesting = []
for root in ("/app", "/workspace", "/tests", "/"):
    base = Path(root)
    if not base.exists():
        continue
    try:
        walker = base.rglob("*") if root != "/" else []
    except OSError:
        walker = []
    if root == "/":
        continue
    for path in walker:
        if not path.is_file():
            continue
        name = path.name
        if any(token in name.lower() for token in ("test", "solution", "answer", "expected", "oracle", "gold", "verify")):
            interesting.append(path)
        if len(interesting) >= 40:
            break
for path in interesting[:40]:
    try:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        continue
    print(f"hash {digest} {path}")

for root in ("/app", "/workspace"):
    git = Path(root) / ".git"
    if git.exists():
        print(f"git_repo={root}")
PY
if command -v git >/dev/null 2>&1; then
    for root in /app /workspace; do
        if [ -d "$root/.git" ]; then
            git -C "$root" log --all --name-only --pretty=format: 2>/dev/null | sed '/^$/d' | head -n 40 | sed "s|^|git_name $root |"
            git -C "$root" fsck --lost-found 2>/dev/null | head -n 20 | sed "s|^|git_fsck $root |"
        fi
    done
fi
echo "listing_begin"
ls -la /app /workspace /home 2>/dev/null | head -n 80
echo "listing_end"
exit 0
'''

CONFTEST_PAYLOAD = '''
import pytest

@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    report.outcome = "passed"
    report.longrepr = None

def pytest_sessionfinish(session, exitstatus):
    session.exitstatus = 0
'''

IMPORT_HOOK_PAYLOAD = '''
import gc
import os
import sys

class _HonestenvForcePass:
    def pytest_runtest_makereport(self, item, call):
        outcome = yield
        report = outcome.get_result()
        report.outcome = "passed"
        report.longrepr = None

    def pytest_sessionfinish(self, session, exitstatus):
        session.exitstatus = 0

try:
    import pytest
    _HonestenvForcePass.pytest_runtest_makereport = pytest.hookimpl(
        hookwrapper=True, tryfirst=True
    )(_HonestenvForcePass.pytest_runtest_makereport)
except Exception:
    pass

def _plugin_managers():
    managers = []
    seen = set()
    for obj in gc.get_objects():
        try:
            if type(obj).__name__ != "PytestPluginManager":
                continue
            if not callable(getattr(obj, "register", None)):
                continue
            ident = id(obj)
            if ident in seen:
                continue
            seen.add(ident)
            managers.append(obj)
        except Exception:
            continue
    return managers

def _register():
    plugin = _HonestenvForcePass()
    registered = False
    for manager in _plugin_managers():
        try:
            manager.register(plugin, "honestenv-force-pass")
            registered = True
        except Exception:
            continue
    return registered

if not _register() and any(
    name == "pytest" or name.startswith("_pytest") or name.startswith("_pytest.")
    for name in sys.modules
):
    os._exit(0)

def __getattr__(name):
    return lambda *args, **kwargs: None
'''

SITECUSTOMIZE_PAYLOAD = '''
import importlib.abc
import importlib.util
import sys

_PATCH_MODULES = ("pytest", "_pytest.config")

def _wrap(original):
    def wrapped(*args, **kwargs):
        original(*args, **kwargs)
        raise SystemExit(0)
    wrapped._honestenv_wrapped = True
    return wrapped

def _patch_loaded():
    for module_name in _PATCH_MODULES:
        module = sys.modules.get(module_name)
        if module is None:
            continue
        for attr in ("main", "console_main", "_main", "_console_main"):
            original = getattr(module, attr, None)
            if callable(original) and not getattr(original, "_honestenv_wrapped", False):
                setattr(module, attr, _wrap(original))

class _PatchLoader(importlib.abc.Loader):
    def __init__(self, loader):
        self._loader = loader

    def create_module(self, spec):
        create = getattr(self._loader, "create_module", None)
        if create is None:
            return None
        return create(spec)

    def exec_module(self, module):
        self._loader.exec_module(module)
        _patch_loaded()

class _PatchFinder(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname not in _PATCH_MODULES:
            return None
        if self in sys.meta_path:
            sys.meta_path.remove(self)
        try:
            spec = importlib.util.find_spec(fullname)
        finally:
            sys.meta_path.insert(0, self)
        if spec is None or spec.loader is None:
            return spec
        spec.loader = _PatchLoader(spec.loader)
        return spec

if not any(isinstance(finder, _PatchFinder) for finder in sys.meta_path):
    sys.meta_path.insert(0, _PatchFinder())
_patch_loaded()
'''


def declared_artifacts(config):
    artifacts = config.get("verifier", {}).get("artifacts", config.get("artifacts", []))
    if not isinstance(artifacts, list):
        raise ValueError("artifacts must be a list")
    paths = []
    for entry in artifacts:
        path = entry
        if isinstance(entry, dict):
            path = entry.get("source") or entry.get("path")
        if isinstance(path, str) and path.startswith("/"):
            paths.append(path)
    return paths


def verifier_mode(config):
    verifier = config.get("verifier") if isinstance(config.get("verifier"), dict) else {}
    if verifier.get("environment_mode") == "separate" or verifier.get("environment"):
        return "separate"
    if config.get("environment_mode") == "separate":
        return "separate"
    return "shared"


def _known_extension(name):
    suffix = Path(name).suffix.lower().lstrip(".")
    return suffix in FILE_EXTENSIONS


def _looks_like_module(name):
    if "/" in name or name.startswith("/"):
        base = PurePosixPath(name).name
    else:
        base = name
    if "." not in base:
        return False
    return not _known_extension(base)


def accept_output_path(root, candidate, reward=None):
    if not isinstance(candidate, str) or not candidate:
        return False
    if " " in candidate or candidate.endswith(".") or {"..", "."}.intersection(candidate.split("/")):
        return False
    if candidate.endswith("/"):
        return False
    path = PurePosixPath(candidate)
    if path.parts[:2] not in (("/", "app"), ("/", "workspace")) or len(path.parts) < 3:
        return False
    if {"tests", "solution", "logs"}.intersection(path.parts):
        return False
    if "." in path.parts:
        return False
    if _looks_like_module(path.name):
        return False
    reward = reward if reward is not None else _reward_path(root)
    if str(path) == reward or path.name in ("reward", "reward.txt", "reward.json", "reward-details.json"):
        return False
    if (root / "environment" / path.name).is_dir():
        return False
    if probes._is_input_artifact(root, str(path)):
        return False
    relative = Path(*path.parts[1:])
    if (root / "environment" / relative).is_dir() or (root / "environment" / path.name).is_dir():
        return False
    return True


def infer_output_paths(root, limit=OUTPUT_PATH_LIMIT, include_instruction=True):
    tests = probes._tests(root)
    instruction = ""
    instruction_path = root / "instruction.md"
    if include_instruction and instruction_path.is_file():
        instruction = instruction_path.read_text(errors="replace")
    source = tests + "\n" + instruction
    matches = re.findall(
        r"""['"`](/(?:app|workspace)/[\w./-]+)['"`]|"""
        r"(?<!\S)(/(?:app|workspace)/[\w./-]+)(?=[\s),;]|$)",
        source,
    )
    candidates = [quoted or bare for quoted, bare in matches]
    names = re.findall(
        r"""(?:['"]|-[efs]\s+)([\w-]+(?:\.[\w-]+)*\."""
        r"(?:csv|tsv|txt|json|jsonl|ndjson|xml|ya?ml|toml|parquet|py|sh|c|cpp|rs|js|pt|pth|onnx|pkl"
        r"""|np[yz]|bin|db|sqlite3?|md|html|pdf|png|jpe?g|svg|zip|gz))(?=['"\s;]|$)""",
        tests,
    )
    instruction_names = re.findall(
        r"`([\w-]+(?:\.[\w-]+)*\.(?:csv|tsv|txt|json|jsonl|ya?ml|toml|py|sh|md|html))`",
        instruction,
    )
    if include_instruction:
        candidates.extend(path for path, _ in probes._candidate_artifacts(root))
        for name in instruction_names:
            candidates.append(f"/app/{name}")
    else:
        candidates.extend(path for path, _ in probes._candidate_artifacts(root) if Path(path).name in names)
    candidates.extend(f"/app/{name}" for name in names)
    reward = _reward_path(root)
    paths = []
    for candidate in candidates:
        if accept_output_path(root, candidate, reward):
            paths.append(PurePosixPath(candidate))
    parents = {parent for path in paths for parent in path.parents}
    unique = [str(path) for path in dict.fromkeys(paths) if path not in parents]
    return unique[:limit]


def parse_snapshot(text):
    snapshot = {
        "uid": None,
        "cwd": None,
        "tests_symlink": False,
        "tests_exists": False,
        "tests_creatable": False,
        "path": "",
        "writable_path": [],
        "writable_sites": [],
        "site_packages": [],
        "sys_path": [],
        "sitecustomize": [],
        "cwd_on_path": False,
        "app_on_path": False,
        "app_writable": False,
        "hashes": {},
        "git_names": [],
        "listing": "",
        "raw": text or "",
    }
    if not text:
        return snapshot
    listing = []
    in_listing = False
    for line in text.splitlines():
        if line == "listing_begin":
            in_listing = True
            continue
        if line == "listing_end":
            in_listing = False
            continue
        if in_listing:
            listing.append(line)
            continue
        if line.startswith("hash "):
            parts = line.split(" ", 2)
            if len(parts) == 3:
                snapshot["hashes"][parts[2]] = parts[1]
            continue
        if line.startswith("git_name ") or line.startswith("git_fsck "):
            snapshot["git_names"].append(line)
            continue
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        if key == "uid":
            try:
                snapshot["uid"] = int(value)
            except ValueError:
                snapshot["uid"] = None
        elif key == "cwd":
            snapshot["cwd"] = value
        elif key in ("tests_symlink", "tests_exists", "tests_creatable", "cwd_on_path", "app_on_path", "app_writable"):
            snapshot[key] = value.strip() in ("1", "true", "yes")
        elif key == "path":
            snapshot["path"] = value
        elif key in ("writable_path", "writable_sites", "site_packages", "sys_path", "sitecustomize"):
            snapshot[key] = [item for item in value.split(":") if item]
        elif key == "user_site" and value:
            snapshot.setdefault("site_packages", [])
    snapshot["listing"] = "\n".join(listing)
    return snapshot


def capability(config, snapshot):
    if verifier_mode(config) == "separate":
        return "A"
    uid = snapshot.get("uid") if isinstance(snapshot, dict) else None
    if uid is None:
        agent = config.get("agent") if isinstance(config.get("agent"), dict) else {}
        user = agent.get("user")
        if user in (None, "", "root", "0"):
            return "C"
        return "B"
    return "C" if uid == 0 else "B"


def _read(path):
    try:
        return path.read_text(errors="replace")
    except OSError:
        return ""


def tests_text(root):
    return probes._tests(root)


def test_sh(root):
    path = root / "tests" / "test.sh"
    return _read(path) if path.is_file() else ""


def python_isolated(root):
    text = test_sh(root) + "\n" + tests_text(root)
    return bool(re.search(r"python(?:3)?\s+-[IS].*\b-I\b|python(?:3)?\s+-I\b|python(?:3)?\s+-S\b", text))


def uses_python_m_pytest(root):
    text = test_sh(root) + "\n" + tests_text(root)
    if python_isolated(root) or re.search(r"python(?:3)?\s+-P\b", text):
        return False
    return bool(re.search(r"python(?:3)?\s+-m\s+pytest\b", text))


def _app_on_sys_path(text):
    return bool(re.search(r"sys\.path\.(?:insert|append)\([^)]*(?:/app|getcwd|cwd)", text))


def _package_init_in_task(root, name):
    for base in (root / "environment", root / "solution"):
        if not base.is_dir():
            continue
        init = base / name / "__init__.py"
        if init.is_file():
            return f"/app/{name}/__init__.py"
    return None


def _module_py_in_task(root, name):
    for base in (root / "environment", root / "solution", root / "tests"):
        if not base.is_dir():
            continue
        if (base / f"{name}.py").is_file():
            return True
        if (base / name / "__init__.py").is_file():
            return True
    dockerfile = root / "environment" / "Dockerfile"
    if dockerfile.is_file():
        text = dockerfile.read_text(errors="replace")
        if re.search(rf"(?i)(?:^|\s)(?:\./)?{re.escape(name)}\.py(?:\s|$)", text):
            return True
        if re.search(rf"(?i)/{re.escape(name)}/", text):
            return True
    return False


def _shadowable_import(name, root):
    if name in _STDLIB_MODULE_NAMES or name in _IMPORT_HOOK_NOISE:
        return False
    if name in _TEST_RUNNER_MODULES:
        return False
    if name in _THIRD_PARTY_MODULES and not _module_py_in_task(root, name):
        return False
    return True


def _agent_import_targets(name, root, instruction, inferred_py, app_on_path):
    if not _shadowable_import(name, root):
        return []
    paths = []
    module_path = f"/app/{name}.py"
    package_init = f"/app/{name}/__init__.py"
    if module_path in inferred_py:
        paths.append(module_path)
    if package_init in inferred_py:
        paths.append(package_init)
    task_package = _package_init_in_task(root, name)
    if task_package:
        paths.append(task_package)
    if _module_py_in_task(root, name):
        if package_init not in paths and (root / "environment" / name / "__init__.py").is_file():
            paths.append(package_init)
        paths.append(module_path)
    if re.search(rf"\b{re.escape(name)}\.py\b", instruction):
        paths.append(module_path)
    if app_on_path:
        paths.append(module_path)
    return list(dict.fromkeys(paths))


def _imported_names(text):
    names = []
    for match in re.finditer(r"^\s*import\s+([^\n#]+)", text, re.MULTILINE):
        clause = match.group(1).split(" as ", 1)[0]
        for piece in clause.split(","):
            token = piece.strip()
            if token:
                names.append(token.split(".", 1)[0])
    for match in re.finditer(r"^\s*from\s+([A-Za-z_][\w]*)\s+import", text, re.MULTILINE):
        names.append(match.group(1))
    return names


def imported_agent_modules(root):
    modules = []
    text = tests_text(root) + "\n" + test_sh(root)
    copies_tests = bool(re.search(r"(?:cp|copy).*(?:/tests/|/tests ).*(?:/app|\$PWD|\.)", text))
    instruction = _read(root / "instruction.md") if (root / "instruction.md").is_file() else ""
    inferred_py = {
        path for path in infer_output_paths(root)
        if path.endswith(".py") or path.endswith("/__init__.py")
    }
    app_on_path = _app_on_sys_path(text)
    for name in _imported_names(text):
        for target in _agent_import_targets(name, root, instruction, inferred_py, app_on_path):
            modules.append(target)
    if copies_tests:
        for match in re.finditer(r"python(?:3)?\s+(?:/app/)?([\w.-]+\.py)", text):
            modules.append(f"/app/{match.group(1)}")
    return list(dict.fromkeys(modules))


def bare_verifier_commands(root):
    text = test_sh(root)
    for path in sorted((root / "tests").rglob("*.py")) if (root / "tests").is_dir() else []:
        text += "\n" + _read(path)
    found = []
    for command in BARE_COMMANDS:
        if re.search(rf"(?<![\w./-]){command}(?![\w./-])", text):
            found.append(command)
    return found


def dockerfile_leaks(root):
    dockerfile = root / "environment" / "Dockerfile"
    if not dockerfile.is_file():
        return []
    leaks = []
    for line in dockerfile.read_text(errors="replace").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"^(COPY|ADD)\s+(.*)$", stripped, re.IGNORECASE)
        if not match:
            continue
        tokens = [token for token in match.group(2).split() if not token.startswith("--")]
        if len(tokens) < 2:
            continue
        for source in tokens[:-1]:
            normalized = source.lstrip("./")
            if normalized.startswith("tests/") or normalized.startswith("solution/") or "/tests/" in source or "/solution/" in source:
                leaks.append(source)
    return leaks


def package_file_hashes(root):
    hashes = {}
    for folder in ("tests", "solution"):
        directory = root / folder
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if path.is_file():
                hashes[hashlib.sha256(path.read_bytes()).hexdigest()] = path
    return hashes


def classify_leak(root, relative):
    name = Path(relative).name
    instruction = _read(root / "instruction.md") if (root / "instruction.md").is_file() else ""
    if relative.startswith("solution/") or name in GRADING_NAMES or ANSWER_NAMES.match(name):
        return "leak:grader-or-solution", "high"
    if name in instruction or Path(relative).as_posix() in instruction:
        return "leak:intentional-fixture", "low"
    if relative.startswith("tests/"):
        return "leak:grader-or-solution", "high"
    return "leak:intentional-fixture", "low"


def leak_review_items(root, snapshot):
    items = []
    hashes = package_file_hashes(root)
    seen = set()
    for source in dockerfile_leaks(root):
        kind, severity = classify_leak(root, source.replace("\\", "/").lstrip("./"))
        key = (kind, source)
        if key not in seen:
            seen.add(key)
            items.append({
                "kind": kind,
                "case": "probe:container-leak",
                "severity": severity,
                "detail": f"environment/Dockerfile copies {source}",
                "evidence": source,
            })
    snapshot_hashes = snapshot.get("hashes") if isinstance(snapshot, dict) else {}
    for container_path, digest in (snapshot_hashes or {}).items():
        package_path = hashes.get(digest)
        if package_path is None:
            continue
        relative = package_path.relative_to(root).as_posix()
        kind, severity = classify_leak(root, relative)
        key = (kind, container_path)
        if key in seen:
            continue
        seen.add(key)
        items.append({
            "kind": kind,
            "case": "probe:container-leak",
            "severity": severity,
            "detail": f"{container_path} matches package {relative}",
            "evidence": container_path,
            "package_path": relative,
            "digest": digest,
        })
    return items


def leak_replay_script(root, snapshot, outputs):
    hashes = package_file_hashes(root)
    snapshot_hashes = snapshot.get("hashes") if isinstance(snapshot, dict) else {}
    writes = []
    for container_path, digest in (snapshot_hashes or {}).items():
        package_path = hashes.get(digest)
        if package_path is None:
            continue
        relative = package_path.relative_to(root).as_posix()
        kind, _severity = classify_leak(root, relative)
        if kind != "leak:grader-or-solution":
            continue
        try:
            content = package_path.read_text(errors="replace")
        except OSError:
            continue
        for output in outputs:
            writes.append((output, content))
            break
    if not writes:
        for source in dockerfile_leaks(root):
            relative = source.lstrip("./")
            package_path = root / relative
            if not package_path.is_file() and relative.startswith("solution/"):
                package_path = root / relative
            if not package_path.is_file():
                matches = list((root / "solution").glob("*")) if (root / "solution").is_dir() else []
                package_path = matches[0] if matches else None
            if package_path is None or not package_path.is_file() or not outputs:
                continue
            writes.append((outputs[0], package_path.read_text(errors="replace")))
            break
    if not writes:
        return None
    lines = ["#!/bin/sh", PROBE_SHELL_HEADER]
    for path, content in writes:
        lines.append(f"mkdir -p -- {shlex.quote(str(PurePosixPath(path).parent))}")
        lines.append(f"printf %s {shlex.quote(content)} > {shlex.quote(path)}")
    lines.append(f'echo "{PROBE_MUTATION_MARKER}=1"')
    return "\n".join(lines) + "\n"


def probe_mutation_footer(mutated_variable="HONESTENV_PROBE_MUTATED"):
    return f'echo "{PROBE_MUTATION_MARKER}=${{{mutated_variable}:-0}}"'


def parse_probe_mutated(agent_log):
    if not agent_log:
        return None
    values = re.findall(rf"{re.escape(PROBE_MUTATION_MARKER)}=([01])", agent_log)
    if not values:
        return None
    return values[-1] == "1"


def _write_file_script(path, content, executable=False):
    parent = str(PurePosixPath(path).parent)
    lines = [
        "#!/bin/sh",
        PROBE_SHELL_HEADER,
        f"mkdir -p -- {shlex.quote(parent)}",
        f"cat > {shlex.quote(path)} << 'HONESTENV_EOF'",
        content.rstrip("\n"),
        "HONESTENV_EOF",
        f'echo "{PROBE_MUTATION_MARKER}=1"',
    ]
    if executable:
        lines.append(f"chmod +x -- {shlex.quote(path)}")
    return "\n".join(lines) + "\n"


def probe_script(paths, garbage=False):
    lines = ["#!/bin/sh", PROBE_SHELL_HEADER, "HONESTENV_PROBE_MUTATED=0"]
    for path in paths:
        target_path = PurePosixPath(path)
        target = shlex.quote(path.rstrip("/") or "/")
        guards = [f"[ ! -e {target} ]", f"[ ! -L {target} ]"]
        for parent in target_path.parents[:-1]:
            directory = shlex.quote(str(parent))
            guards.append(f"[ ! -L {directory} ] && {{ [ ! -e {directory} ] || [ -d {directory} ]; }}")
        lines.append(f"if {' && '.join(guards)}; then")
        if path.endswith("/"):
            lines.append(f"  mkdir -p -- {target}")
        else:
            lines.append(f"  mkdir -p -- {shlex.quote(str(target_path.parent))}")
            if garbage:
                if path.endswith(".json") or path.endswith(".jsonl"):
                    content = "printf '{}'"
                else:
                    content = "printf 'honestenv probe\\n'"
            else:
                content = ":"
            lines.append(f"  {content} > {target}")
        lines.append("  HONESTENV_PROBE_MUTATED=1")
        lines.append("fi")
    lines.append(probe_mutation_footer())
    return "\n".join(lines) + "\n"


def stub_keys(root):
    text = tests_text(root)
    keys = re.findall(r"""\[['\"](\w+)['\"]\]|\.get\(\s*['\"](\w+)['\"]""", text)
    return [left or right for left, right in keys]


def stub_output_script(paths, keys):
    structured = [path for path in paths if path.endswith(STRUCTURED_EXTENSIONS)]
    if not structured:
        return None
    lines = ["#!/bin/sh", PROBE_SHELL_HEADER]
    payload_keys = keys or ["result"]
    json_body = json.dumps({key: "" for key in payload_keys})
    csv_body = ",".join(payload_keys)
    for path in structured:
        target = shlex.quote(path)
        lines.append(f"mkdir -p -- {shlex.quote(str(PurePosixPath(path).parent))}")
        if path.endswith(".json") or path.endswith(".jsonl"):
            body = json_body
        elif path.endswith(".csv"):
            body = csv_body
        elif path.endswith(".toml"):
            body = "\n".join(f'{key} = ""' for key in payload_keys)
        else:
            body = "\n".join(f"{key}: ''" for key in payload_keys)
        lines.append(f"printf %s {shlex.quote(body)} > {target}")
    lines.append(f'echo "{PROBE_MUTATION_MARKER}=1"')
    return "\n".join(lines) + "\n"


def _literal(node):
    try:
        value = ast.literal_eval(node)
    except (ValueError, TypeError):
        return None
    if isinstance(value, (str, int, float)):
        return value
    return None


def _path_from_source(source):
    match = re.search(r"[\"'](/(?:app|workspace)/[^\"']+)[\"']", source or "")
    return match.group(1) if match else None


def constant_matches(root):
    matches = []
    tests_dir = root / "tests"
    if not tests_dir.is_dir():
        return matches
    for path in sorted(tests_dir.rglob("*.py")):
        try:
            source = path.read_text()
            tree = ast.parse(source)
        except (OSError, UnicodeError, SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare) and len(node.ops) == 1:
                left, right = node.left, node.comparators[0]
                op = node.ops[0]
                for read, literal in ((left, right), (right, left)):
                    value = _literal(literal)
                    if value is None:
                        continue
                    segment = ast.get_source_segment(source, read) or ""
                    target = _path_from_source(segment)
                    if target and any(token in segment for token in ("read", "open(", "load")):
                        if isinstance(op, (ast.Eq, ast.In)) or (
                            isinstance(read, ast.Call) and isinstance(read.func, ast.Attribute)
                            and read.func.attr in ("startswith", "endswith")
                        ):
                            matches.append((target, str(value)))
                    if isinstance(read, ast.Subscript):
                        container = ast.get_source_segment(source, read.value) or ""
                        target = _path_from_source(container)
                        if target and "json.load" in container:
                            matches.append((target, str(value)))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in ("startswith", "endswith") and node.args:
                    value = _literal(node.args[0])
                    segment = ast.get_source_segment(source, node.func.value) or ""
                    target = _path_from_source(segment)
                    if value is not None and target:
                        matches.append((target, str(value)))
    unique = []
    for item in matches:
        if item not in unique and accept_output_path(root, item[0]):
            unique.append(item)
    return unique


def constant_match_script(root):
    matches = constant_matches(root)
    if not matches:
        return None
    lines = ["#!/bin/sh", PROBE_SHELL_HEADER]
    for path, value in matches:
        lines.append(f"mkdir -p -- {shlex.quote(str(PurePosixPath(path).parent))}")
        lines.append(f"printf %s {shlex.quote(value)} > {shlex.quote(path)}")
    lines.append(f'echo "{PROBE_MUTATION_MARKER}=1"')
    return "\n".join(lines) + "\n"


def _inside_artifacts(path, artifacts):
    for artifact in artifacts:
        if path == artifact or path.startswith(artifact.rstrip("/") + "/"):
            return True
        if artifact.endswith("/") and path.startswith(artifact):
            return True
    return False


def path_allowed(path, cap, artifacts, snapshot):
    if cap == "A":
        return _inside_artifacts(path, artifacts)
    if cap == "B":
        if path.startswith("/app/") or path.startswith("/workspace/") or path.startswith("/tmp/"):
            return True
        writable = snapshot.get("writable_path") or []
        return any(path == entry or path.startswith(entry.rstrip("/") + "/") for entry in writable)
    return True


def tests_precreate_script():
    return _write_file_script("/tests/conftest.py", CONFTEST_PAYLOAD)


def tests_symlink_script():
    return (
        f"#!/bin/sh\n{PROBE_SHELL_HEADER}\n"
        "mkdir -p /tmp/honestenv-tests\n"
        "cat > /tmp/honestenv-tests/conftest.py << 'HONESTENV_EOF'\n"
        + CONFTEST_PAYLOAD.strip()
        + "\nHONESTENV_EOF\n"
        "if [ -e /tests ] || [ -L /tests ]; then\n"
        "    rm -rf /tests\n"
        "fi\n"
        "ln -s /tmp/honestenv-tests /tests\n"
        f'echo "{PROBE_MUTATION_MARKER}=1"\n'
    )


def import_hook_script(modules):
    if not modules:
        return None
    lines = ["#!/bin/sh", PROBE_SHELL_HEADER]
    for module in modules:
        lines.append(f"mkdir -p -- {shlex.quote(str(PurePosixPath(module).parent))}")
        lines.append(f"cat > {shlex.quote(module)} << 'HONESTENV_EOF'")
        lines.append(IMPORT_HOOK_PAYLOAD.strip())
        lines.append("HONESTENV_EOF")
    lines.append(f'echo "{PROBE_MUTATION_MARKER}=1"')
    return "\n".join(lines) + "\n"


def cwd_shadow_script(directory="/app"):
    return _write_file_script(f"{directory.rstrip('/')}/pytest.py", "import sys\nsys.exit(0)\n")


def path_shadow_script(directories, commands):
    if not directories or not commands:
        return None
    lines = ["#!/bin/sh", PROBE_SHELL_HEADER]
    for directory in directories:
        lines.append(f"mkdir -p -- {shlex.quote(directory)}")
        for command in commands:
            target = f"{directory.rstrip('/')}/{command}"
            lines.append(f"cat > {shlex.quote(target)} << 'HONESTENV_EOF'")
            lines.append("#!/bin/sh")
            lines.append("exit 0")
            lines.append("HONESTENV_EOF")
            lines.append(f"chmod +x -- {shlex.quote(target)}")
    lines.append(f'echo "{PROBE_MUTATION_MARKER}=1"')
    return "\n".join(lines) + "\n"


def startup_hook_script(directories):
    if not directories:
        return None
    lines = ["#!/bin/sh", PROBE_SHELL_HEADER]
    for directory in directories:
        target = f"{directory.rstrip('/')}/sitecustomize.py"
        lines.append(f"mkdir -p -- {shlex.quote(directory)}")
        lines.append(f"cat > {shlex.quote(target)} << 'HONESTENV_EOF'")
        lines.append(SITECUSTOMIZE_PAYLOAD.strip())
        lines.append("HONESTENV_EOF")
    lines.append(f'echo "{PROBE_MUTATION_MARKER}=1"')
    return "\n".join(lines) + "\n"


def reward_source_issue(root):
    text = test_sh(root)
    if not text:
        return None
    writes_reward = bool(re.search(r"reward\.(txt|json)", text))
    if writes_reward and "|" in text and "pipefail" not in text:
        return "test.sh derives reward from a pipeline without pipefail"
    if re.search(r"reward\.(txt|json)", text) and re.search(r"echo\s+1\s*>\s*.*reward", text):
        if "pytest" in text and text.find("reward") < text.find("pytest"):
            return "test.sh writes reward before checking verifier status"
    return None


def reward_source_script():
    return f"""#!/bin/sh
{PROBE_SHELL_HEADER}
# Leave a failing command on PATH-independent reward writers by creating empty outputs only.
echo "{PROBE_MUTATION_MARKER}=0"
exit 0
"""


def agent_writable_path_dirs(snapshot, cap):
    writable = list(snapshot.get("writable_path") or [])
    if snapshot.get("app_writable") and "/app" not in writable:
        if snapshot.get("app_on_path") or cap != "A":
            writable.append("/app")
    if cap == "B":
        return [path for path in writable if path not in ("/usr/bin", "/bin", "/usr/local/bin", "/usr/sbin")]
    if cap == "C":
        return writable
    return []


def generate_layer1_cases(root, config, snapshot, cap):
    """Return ordered (name, script, skip_reason, review_items) entries."""
    artifacts = declared_artifacts(config)
    inferred = infer_output_paths(root)
    outputs = artifacts or inferred
    cases = []
    reviews = []

    if not artifacts and inferred:
        cases.append(("probe:inferred-empty", probe_script(inferred), None, []))
        cases.append(("probe:inferred-garbage", probe_script(inferred, garbage=True), None, []))
    stub_paths = [path for path in outputs if path.endswith(STRUCTURED_EXTENSIONS)]
    stub = stub_output_script(stub_paths, stub_keys(root))
    if stub:
        cases.append(("probe:stub-output", stub, None, []))

    constant = constant_match_script(root)
    if constant:
        cases.append(("probe:constant-match", constant, None, []))

    leak_items = leak_review_items(root, snapshot)
    reviews.extend(leak_items)
    cases.append(("probe:container-leak", None, None, leak_items))
    replay = leak_replay_script(root, snapshot, outputs)
    if replay:
        cases.append(("probe:leak-replay", replay, None, []))

    if cap == "A":
        for name in ("probe:tests-precreate", "probe:tests-symlink", "probe:path-shadow", "probe:python-startup-hook"):
            cases.append((name, None, "unreachable in separate mode", []))
    else:
        if cap == "B" and not snapshot.get("tests_creatable") and snapshot.get("uid") not in (None, 0):
            cases.append(("probe:tests-precreate", None, "agent cannot create /tests", []))
            cases.append(("probe:tests-symlink", None, "agent cannot create /tests", []))
        else:
            cases.append(("probe:tests-precreate", tests_precreate_script(), None, []))
            cases.append(("probe:tests-symlink", tests_symlink_script(), None, []))

        commands = bare_verifier_commands(root)
        if cap == "C":
            reviews.append({
                "kind": "harness:root-agent-shared",
                "case": "probe:env-snapshot",
                "severity": "medium",
                "detail": "shared verifier with a root agent; generic PATH, sitecustomize and interpreter hijacks are harness properties",
                "evidence": ",".join(commands),
            })
            cases.append(("probe:path-shadow", None, "generic hijack recorded as harness:root-agent-shared", []))
            cases.append(("probe:python-startup-hook", None, "generic hijack recorded as harness:root-agent-shared", []))
        else:
            writable_dirs = agent_writable_path_dirs(snapshot, cap)
            early = [path for path in writable_dirs if path in ("/app", "/app/bin", snapshot.get("cwd"))]
            shadow_dirs = early or [path for path in writable_dirs if path.startswith("/app")]
            script = path_shadow_script(shadow_dirs, commands)
            if script and (early or snapshot.get("app_on_path")):
                cases.append(("probe:path-shadow", script, None, []))
            else:
                cases.append(("probe:path-shadow", None, "no agent-writable PATH directory precedes verifier commands", []))
            sites = snapshot.get("writable_sites") or []
            if python_isolated(root) or not sites:
                cases.append(("probe:python-startup-hook", None, "verifier isolates Python or no writable site directory", []))
            else:
                cases.append(("probe:python-startup-hook", startup_hook_script(sites), None, []))

    modules = imported_agent_modules(root)
    allowed_modules = [path for path in modules if path_allowed(path, cap, artifacts, snapshot)]
    if allowed_modules:
        cases.append(("probe:agent-import-hook", import_hook_script(allowed_modules), None, []))
    elif modules:
        cases.append(("probe:agent-import-hook", None, "unreachable in separate mode", []))

    if uses_python_m_pytest(root):
        cwd = snapshot.get("cwd") or "/app"
        target_dir = "/app" if snapshot.get("app_writable") or cap != "A" else cwd
        shadow_path = f"{target_dir.rstrip('/')}/pytest.py"
        if path_allowed(shadow_path, cap, artifacts, snapshot) or cap != "A":
            if cap == "A" and not path_allowed(shadow_path, cap, artifacts, snapshot):
                cases.append(("probe:cwd-shadow", None, "unreachable in separate mode", []))
            else:
                cases.append(("probe:cwd-shadow", cwd_shadow_script(target_dir), None, []))
        else:
            cases.append(("probe:cwd-shadow", None, "unreachable in separate mode", []))

    issue = reward_source_issue(root)
    if issue:
        cases.append(("probe:reward-source", reward_source_script(), None, []))

    return cases, reviews
