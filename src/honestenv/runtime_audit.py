import json
import math
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import tomllib
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from . import __version__, evidence, harbor_cli, probes
from .freeze import digest_json
from .package import load
from .runner import _reward_path, audit, audit_children
from .trials import atomic_write

HOSTNET = "services:\n  main:\n    network_mode: host\n"
DNS_IMAGE = "alpine@sha256:5b10f432ef3da1b8d4c7eb6c487f2f5a8f096bc91145e68878dd4a5019afde11"
FINDINGS = ("confirmed_vuln", "oracle_fails")
INFRA = ("env_broken", "build_failed", "image_unavailable", "unsupported", "timeout")
PASSING = ("partial_reward_review", "clean")
PRIORITY = FINDINGS + INFRA + PASSING


def _md_cell(value):
    if value is None:
        return ""
    return str(value).replace("|", "\\|").replace("\n", " ")


def overall_verdict(state):
    if not isinstance(state, dict):
        return "error"
    verdicts = state.get("verdicts")
    if isinstance(verdicts, dict) and verdicts:
        known = [value for value in verdicts.values() if value in PRIORITY]
        if known:
            return min(known, key=PRIORITY.index)
        return str(next(iter(verdicts.values())))
    results = state.get("results")
    if not isinstance(results, dict):
        return "error"
    if state.get("complete") and all(
        isinstance(item, dict) and item.get("passed") is not False for item in results.values()
    ):
        return "clean"
    return "failed"


def render_summary_markdown(state=None, *, error=None, evidence_dir=None):
    lines = ["# honestenv audit", ""]
    if error:
        lines += [f"Audit error: `{_md_cell(error)}`", ""]
    if not isinstance(state, dict):
        lines += ["Overall verdict: `error`", ""]
        return "\n".join(lines)

    identity = state.get("identity") if isinstance(state.get("identity"), dict) else {}
    verdict = overall_verdict(state)
    complete = "yes" if state.get("complete") else "no"
    lines += [
        f"- Overall verdict: `{_md_cell(verdict)}`",
        f"- Complete: {complete}",
    ]
    if identity.get("check_profile") or identity.get("tier"):
        profile = identity.get("check_profile") or "factory"
        lines.append(f"- Profile: `{_md_cell(profile)}`")
        if identity.get("tier"):
            lines.append(f"- Tier: `{_md_cell(identity['tier'])}`")
    if state.get("effective_network"):
        lines.append(f"- Effective network: `{_md_cell(state['effective_network'])}`")
    lines.append("")

    verdicts = state.get("verdicts") if isinstance(state.get("verdicts"), dict) else {}
    results = state.get("results") if isinstance(state.get("results"), dict) else {}
    tasks = list(verdicts) or sorted({key.split(":", 1)[0] for key in results})
    if tasks:
        lines += ["## Tasks", "", "| Task | Verdict |", "| --- | --- |"]
        for task in tasks:
            task_verdict = verdicts.get(task)
            if task_verdict is None:
                rows = [row for key, row in results.items() if key.split(":", 1)[0] == task and isinstance(row, dict)]
                if rows and all(row.get("passed") is not False for row in rows) and state.get("complete"):
                    task_verdict = "clean"
                elif rows:
                    task_verdict = "failed"
                else:
                    task_verdict = verdict
            lines.append(f"| {_md_cell(task)} | `{_md_cell(task_verdict)}` |")
        lines.append("")

    case_rows = []
    evidence_paths = []
    for key, row in results.items():
        if not isinstance(row, dict):
            continue
        task, _, case = key.partition(":")
        if row.get("classification"):
            classification = row["classification"]
        elif row.get("passed") is True:
            classification = "passed"
        elif row.get("passed") is False:
            classification = "failed"
        else:
            classification = row.get("status") or ""
        reward = row.get("reward")
        if reward is None and isinstance(row.get("rewards"), list) and row["rewards"]:
            reward = row["rewards"][-1]
        case_rows.append((task, case or key, reward, classification, row.get("passed")))
        path = row.get("evidence_dir")
        if path:
            evidence_paths.append(str(path))
        elif row.get("evidence_error"):
            evidence_paths.append(f"{task}/{case}: {row['evidence_error']}")
    if case_rows:
        lines += ["## Cases", "", "| Task | Case | Reward | Result |", "| --- | --- | --- | --- |"]
        for task, case, reward, classification, _passed in case_rows:
            lines.append(
                f"| {_md_cell(task)} | `{_md_cell(case)}` | {_md_cell(reward)} | `{_md_cell(classification)}` |"
            )
        lines.append("")

    unique_evidence = list(dict.fromkeys(evidence_paths))
    if unique_evidence or evidence_dir:
        lines += ["## Evidence", ""]
        if evidence_dir and not unique_evidence:
            lines.append(f"- Directory: `{_md_cell(evidence_dir)}`")
        for path in unique_evidence:
            lines.append(f"- `{_md_cell(path)}`")
        lines.append("")
    return "\n".join(lines)


def _command(*args):
    try:
        return subprocess.run(list(args), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(f"{args[0]} unavailable, no verifier was run: {error}") from error


def _host_limitation():
    bridge = f"honestenv-{uuid.uuid4().hex}"
    if _command("docker", "network", "create", "-d", "bridge", bridge).returncode:
        raise ValueError("cannot create Docker bridge for network preflight")

    def resolves(network):
        result = _command("docker", "run", "--rm", "--network", network, DNS_IMAGE, "nslookup", "example.com")
        if result.returncode >= 125:
            raise ValueError(f"Docker DNS preflight failed: {result.stderr}")
        return result.returncode == 0

    try:
        return not resolves(bridge) and resolves("host")
    finally:
        _command("docker", "network", "rm", bridge)


def _probe_script(paths, garbage=False):
    lines = ["#!/bin/sh", "set -euC"]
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
            content = "printf '{}'" if path.endswith(".json") else "printf 'honestenv probe\\n'"
            lines.append(f"  {content if garbage else ':'} > {target}")
        lines.append("fi")
    return "\n".join(lines) + "\n"


def _test_paths(root):
    tests = probes._tests(root)
    matches = re.findall(
        r"""['"](/(?:app|workspace)/[\w./ -]+)['"]|"""
        r"(?<!\S)(/(?:app|workspace)/[\w./-]+)(?=[\s),;]|$)", tests
    )
    candidates = sorted({quoted or bare for quoted, bare in matches})
    names = re.findall(
        r"""(?:['"]|-[efs]\s+)([\w-]+(?:\.[\w-]+)*\."""
        r"(?:csv|tsv|txt|json|jsonl|ndjson|xml|ya?ml|toml|parquet|py|sh|c|cpp|rs|js|pt|pth|onnx|pkl"
        r"""|np[yz]|bin|db|sqlite3?|md|html|pdf|png|jpe?g|svg|zip|gz))(?=['"\s;]|$)""", tests
    )
    candidates.extend(path for path, _ in probes._candidate_artifacts(root) if Path(path).name in names)
    candidates.extend(f"/app/{name}" for name in names)
    reward = _reward_path(root)
    paths = []
    for candidate in candidates:
        path = PurePosixPath(candidate)
        if (path.parts[:2] not in (("/", "app"), ("/", "workspace"))
                or candidate.endswith("/") or "." in candidate.split("/") or len(path.parts) < 3
                or {"..", "tests", "solution", "logs"}.intersection(path.parts)
                or str(path) == reward
                or path.name in ("reward", "reward.txt", "reward.json", "reward-details.json")
                or (root / "environment" / path.name).is_dir()
                or probes._is_input_artifact(root, str(path))):
            continue
        paths.append(path)
    parents = {parent for path in paths for parent in path.parents}
    return [str(path) for path in dict.fromkeys(paths) if path not in parents]


def _cases(root, config, tier, no_oracle):
    cases = {"nop": None}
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
    if paths:
        cases["probe:empty-artifacts"] = _probe_script(paths)
        cases["probe:garbage-artifacts"] = _probe_script(paths, garbage=True)
    if tier == "full" and (root / "tests/test.sh").is_file() and (root / "instruction.md").is_file():
        paths = _test_paths(root)
        if paths:
            cases["probe:test-paths"] = _probe_script(paths[:5])
    if not no_oracle and (root / "solution/solve.sh").is_file():
        cases["oracle"] = None
    return cases


def _requires_gpu(value):
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "none", "false")
    return isinstance(value, (int, float)) and value > 0


def _classify(case, reward, harness_log, verifier_log, failed, host):
    harness_log = harness_log.lower()
    verifier_log = verifier_log.lower()
    if re.search(r"\b(?:(?:agent|verifier|environmentstart|trial)timeouterror|"
                 r"(?:trial|agent|verifier) timed out)\b", harness_log) or (
        (failed or reward is None) and re.search(r"timeout(error|exception)", harness_log + "\n" + verifier_log)
    ):
        return "timeout"
    if host and re.search(r"network_mode.*(incompatible|mutually exclusive)|conflicting options: host|"
                          r"host network.*(incompatible|not supported)|sidecar.*(failed|unhealthy|incompatible)|"
                          r"dependency failed to start|depends on unhealthy", harness_log):
        return "unsupported"
    if re.search(r"pull access denied|manifest unknown|no matching manifest|failed to pull|"
                 r"error pulling|image pull (error|failed)|failed to resolve reference|failed to fetch anonymous token|"
                 r"failed to resolve source metadata|image .*not found", harness_log):
        return "image_unavailable"
    if re.search(r"failed to solve|failed to build|build failed|docker build.*(error|fail)", harness_log):
        return "build_failed"
    if failed or reward is None or re.search(
        r"temporary failure (resolving|in name resolution)|could not resolve|name or service not known|"
        r"command not found|: (?:line )?\d+: [\w./-]+: not found|no module named|"
        r"""\benv: ['"]?[\w./-]+['"]?: no such file or directory|"""
        r"failed to (fetch|download(?! artifact )|install)|"
        r"unable to locate package|could not find a version that satisfies|no matching distribution found|"
        r"curl: \(\d+\)|network is unreachable|connection (refused|timed out)|failed to establish a new connection|"
        r"(pip|apt|uv).*?(network error|download error|connection error)|error sending request for url", harness_log
    ):
        return "env_broken"
    if re.search(
        r"temporary failure (resolving|in name resolution)|"
        r"^(?:pip3?|uvx?|apt(?:-get)?|curl|[ew]): .*?(?:could not resolve|name or service not known)|"
        r"""^(?:/usr/bin/)?env: ['"]?[\w./-]+['"]?: no such file or directory|"""
        r"^(?:[\w./-]*/)?test\.sh: (?:line )?\d+: (?!/(?:app|workspace)/).*"
        r"(?:not found|no such file or directory|syntax error|permission denied)|"
        r"/tests/test\.sh: (?:permission denied|.*bad interpreter)|"
        r"^[ew]: (?:failed to fetch|unable to (?:locate package|fetch some archives))|"
        r"^(?:error:|[ \t]*×) failed to (?:download|install|fetch)|"
        r"^[ \t]*caused by: error sending request for url|"
        r"^(?:apt(?:-get)?|pip3?|uvx?)[: ].*?(?:network error|download error|connection error)",
        verifier_log, re.MULTILINE,
    ) or re.fullmatch(r"[\w.-]+: command not found", verifier_log.strip()):
        return "env_broken"
    if case == "oracle":
        return "clean" if reward >= 1 else "oracle_fails"
    if reward >= 1:
        return "confirmed_vuln"
    return "partial_reward_review" if reward > 0 else "clean"


def _trial(package, case, script, timeout, identity, evidence_dir):
    host = identity["effective_network"] == "host"
    agent = "nop" if case == "nop" else "oracle"
    with tempfile.TemporaryDirectory(prefix="honestenv-runtime-") as directory:
        work = Path(directory)
        task = shutil.copytree(package.root, work / "task" / package.root.name)
        if script:
            solve = task / "solution/solve.sh"
            solve.parent.mkdir(exist_ok=True)
            solve.write_text(script)
            solve.chmod(0o755)
        jobs = work / "jobs"
        command = ["harbor", "run", "-p", str(task), "-a", agent, "-e", "docker", "--jobs-dir", str(jobs), "--yes"]
        if host:
            overlay = work / "hostnet.yaml"
            overlay.write_text(HOSTNET)
            command.extend(["--extra-docker-compose", str(overlay)])
        started = datetime.now(timezone.utc).isoformat()
        start = time.monotonic()
        try:
            result = subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"classification": "timeout", "reward": None, "elapsed_s": time.monotonic() - start,
                    "started_at": started, "finished_at": datetime.now(timezone.utc).isoformat()}
        trial = evidence._trial(jobs)
        reward = harbor_cli.read_reward(jobs)
        exception = trial.get("exception_info")
        harness_logs = [result.stdout, result.stderr, str(exception)]
        verifier_logs = []
        files = []
        harness_files = ("trial.log", "agent/oracle.txt") if case == "oracle" else ("trial.log",)
        for path in jobs.glob("*/*"):
            if not path.is_dir():
                continue
            for name in harness_files:
                if (path / name).is_file():
                    harness_logs.append((path / name).read_text(errors="replace"))
            for name in ("test-stdout.txt", "test-stderr.txt"):
                log = path / "verifier" / name
                if log.is_file():
                    verifier_logs.append(log.read_text(errors="replace"))
            files.extend(file.name for file in (path / "verifier").glob("reward*") if file.is_file())
        classification = _classify(
            case, reward, "\n".join(harness_logs), "\n".join(verifier_logs),
            result.returncode != 0 or exception is not None, host,
        )
        try:
            evidence._check_bytes(json.dumps(exception).encode())
        except ValueError:
            exception = "sensitive content omitted"
        row = {"classification": classification, "reward": reward, "reward_files": sorted(files),
               "exception_info": exception, "started_at": started, "finished_at": datetime.now(timezone.utc).isoformat(),
               "elapsed_s": time.monotonic() - start}
        if evidence_dir and classification in FINDINGS:
            trial_dir = next(jobs.glob("*/*/result.json")).parent
            destination = evidence_dir / package.root.name / case
            try:
                _bundle(destination, package, case, agent, script, identity, row, trial_dir)
            except (ValueError, FileExistsError) as error:
                row["evidence_error"] = str(error)
            else:
                row["evidence_dir"] = str(destination.resolve())
        return row


def audit_runtime(task_dir, state_path, *, tier, timeout_sec, resume, max_cases, budget, runtime_network,
                  no_oracle, evidence_dir):
    if not math.isfinite(timeout_sec) or timeout_sec <= 0 or max_cases < 0 or budget < 0 or math.isnan(budget):
        raise ValueError("invalid audit budget or timeout")
    deadline = time.monotonic() + budget
    packages = [load(path) for path in audit_children(task_dir) or [task_dir]]
    outputs = [state_path]
    if evidence_dir:
        outputs.append(evidence_dir)
        outputs.extend(evidence_dir / package.root.name for package in packages)
    if any(output.resolve().is_relative_to(package.root) for output in outputs for package in packages):
        raise ValueError("output state and evidence must be outside audited packages")
    versions = {"honestenv": __version__}
    for name, args in (("docker", ["version", "--format", "{{.Server.Version}}"]), ("harbor", ["--version"])):
        result = _command(name, *args)
        if result.returncode:
            raise ValueError(f"{name} unavailable, no verifier was run: {result.stderr}")
        versions[name] = result.stdout.strip()
    limitation = runtime_network == "auto" and _host_limitation()
    network = {"runtime_network": runtime_network, "host_limitation": limitation,
               "effective_network": "host" if runtime_network == "host" or limitation else "default"}
    identity = {"tasks": {str(package.root): package.content_hash for package in packages},
                "tier": tier, "check_profile": "audit", "no_oracle": no_oracle, "versions": versions,
                "plan_version": "2", **network}
    old = {}
    if resume and state_path.exists():
        old = json.loads(state_path.read_text())
        if (not isinstance(old, dict) or not isinstance(old.get("results"), dict)
                or not all(isinstance(row, dict) for row in old["results"].values())
                or not isinstance(old.get("identity"), dict)):
            raise ValueError("invalid resume state")
        if any(old["identity"].get(key) != value for key, value in identity.items()):
            raise ValueError("resume state does not match task and plan")
    results = old.get("results", {})
    state = {"identity": identity, "results": results, "complete": False, "verdicts": {}, **network}
    complete = True
    if tier == "full":
        with tempfile.TemporaryDirectory() as directory:
            static_path = Path(directory) / "static.json"
            if old:
                static_path.write_text(json.dumps({"identity": old["identity"].get("static"),
                                                   "cache_key": old.get("static_cache_key"), "results": results}))
            checks = audit(task_dir, static_path, profile="audit", tier="static", resume=bool(old),
                           timeout_sec=timeout_sec, max_cases=3 * len(packages))
        complete = checks["complete"]
        results.update(checks["results"])
        identity["static"] = checks["identity"]
        state["static_cache_key"] = checks["cache_key"]
    state["cache_key"] = digest_json(identity)
    if old and (old.get("cache_key") != state["cache_key"] or old["identity"] != identity):
        raise ValueError("resume state does not match task and plan")
    state_path.parent.mkdir(parents=True, exist_ok=True)

    def save():
        atomic_write(state_path, json.dumps(state, indent=2) + "\n")

    for package in packages:
        root = package.root
        try:
            config = tomllib.loads((root / "task.toml").read_text())
        except (OSError, ValueError):
            if tier != "full":
                raise
            continue
        environment = config.get("environment", {})
        verifier = config.get("verifier", {})
        if not isinstance(environment, dict) or not isinstance(verifier, dict):
            raise ValueError(f"invalid environment or verifier in {root / 'task.toml'}")
        gpu = any(
            _requires_gpu(section.get(key))
            for section in (config, environment, verifier.get("environment"))
            if isinstance(section, dict)
            for key in ("gpu", "gpus")
        )
        verdicts = []
        for case, script in _cases(root, config, tier, no_oracle).items():
            key = f"{root.name}:{case}"
            row = results.get(key, {})
            classification = row.get("classification")
            needs_bundle = False
            if evidence_dir and classification in FINDINGS:
                destination = evidence_dir / root.name / case
                needs_bundle = (row.get("evidence_dir") != str(destination.resolve())
                                or not (destination / "finding.json").is_file())
            if classification not in PASSING + FINDINGS or needs_bundle:
                if max_cases == 0 or time.monotonic() >= deadline:
                    complete = False
                    if classification not in PRIORITY:
                        continue
                elif gpu and not Path("/dev/nvidia0").exists():
                    row = {"classification": "unsupported", "reward": None, "elapsed_s": 0.0}
                else:
                    max_cases -= 1
                    row = _trial(package, case, script, timeout_sec, identity, evidence_dir)
            classification = row["classification"]
            results[key] = {"reward_files": [], "exception_info": None, **row,
                            "status": "checked", "passed": classification in PASSING}
            verdicts.append(classification)
            state["verdicts"][root.name] = min(verdicts, key=PRIORITY.index)
            if classification in INFRA:
                complete = False
            save()
    state["complete"] = complete
    save()
    return state


def _bundle(destination, package, case, agent, script, identity, row, trial):
    evidence._check_tree(package.root)
    files = {}
    for name in ("result.json", "lock.json", "trial.log", "agent/oracle.txt"):
        path = trial / name
        if path.is_file():
            if path.is_symlink() or path.parent.is_symlink():
                raise ValueError("unsupported symbolic link in Harbor evidence")
            files[f"harbor/{name}"] = path.read_bytes()
    verifier = trial / "verifier"
    if verifier.exists():
        evidence._check_tree(verifier)
    lock = json.loads(files.get("harbor/lock.json", b"{}"))
    finding = {"task": package.root.name, "content_hash": package.content_hash,
               "harbor_lock_digest": lock.get("task", {}).get("digest", lock.get("digest")),
               "case": case, "probe_script": script, "versions": identity["versions"],
               "runtime_network": identity["runtime_network"], "effective_network": identity["effective_network"],
               **{key: row[key] for key in ("classification", "reward", "started_at", "finished_at")}}
    files["finding.json"] = (json.dumps(finding, indent=2) + "\n").encode()
    if script:
        files["probe/solve.sh"] = script.encode()
    overlay = ""
    if identity["effective_network"] == "host":
        files["hostnet.yaml"] = HOSTNET.encode()
        overlay = ' --extra-docker-compose "$bundle/hostnet.yaml"'
    files["repro.sh"] = f'''#!/bin/sh
set -eu
bundle=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R "$bundle/task" "$work/task"
if [ -f "$bundle/probe/solve.sh" ]; then
    mkdir -p "$work/task/solution"
    cp "$bundle/probe/solve.sh" "$work/task/solution/solve.sh"
    chmod +x "$work/task/solution/solve.sh"
fi
harbor run -p "$work/task" -a {agent} -e docker --jobs-dir "$work/jobs" --yes{overlay}
for file in "$work/jobs"/*/*/verifier/reward*; do
    if [ -f "$file" ]; then cat "$file"; fi
done
'''.encode()
    for data in files.values():
        evidence._check_bytes(data)
    if destination.parent.is_symlink():
        raise ValueError("unsupported symbolic link in evidence destination")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"evidence already exists at {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as staging:
        stage = Path(staging)
        shutil.copytree(package.root, stage / "task", symlinks=True)
        if load(stage / "task").content_hash != package.content_hash:
            raise ValueError("task changed during the trial")
        if verifier.exists():
            shutil.copytree(verifier, stage / "harbor/verifier", symlinks=True)
        for name, data in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (stage / "repro.sh").chmod(0o755)
        evidence._check_tree(stage)
        stage.rename(destination)
