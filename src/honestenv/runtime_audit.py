import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, adversarial, evidence, harbor_cli
from .docker_cleanup import cleanup_trial_resources
from .process_timeout import run_with_timeout, terminate_process_group
from .adversarial import HARNESS_SCOPED_PROBES
from .freeze import digest_json
from .package import load
from .runner import audit, audit_children, audit_static_gate_count
from .trials import atomic_write

HOSTNET = "services:\n  main:\n    network_mode: host\n"
DNS_IMAGE = "alpine@sha256:5b10f432ef3da1b8d4c7eb6c487f2f5a8f096bc91145e68878dd4a5019afde11"
FINDINGS = ("confirmed_vuln", "oracle_fails")
INFRA = ("env_broken", "build_failed", "image_unavailable", "unsupported", "timeout")
PASSING = ("partial_reward_review", "clean")
PRIORITY = FINDINGS + INFRA + PASSING
OBSERVATIONAL = ("probe:env-snapshot", "probe:container-leak")
PLAN_VERSION = "3"
_TRANSIENT_ENV_BROKEN_RULES = frozenset({
    "missing_reward",
    "harness_infra",
    "verifier_infra",
    "trial_exception",
})



def _counts_toward_task_verdict(case, classification):
    if case in HARNESS_SCOPED_PROBES and classification in FINDINGS + PASSING:
        return False
    return True


def _finding_scope(case):
    if case in HARNESS_SCOPED_PROBES:
        return "harness"
    if str(case).startswith("probe:") or str(case).startswith("adversarial:"):
        return "task"
    return None


def snapshot_captured(snapshot, agent_log):
    if isinstance(snapshot, dict) and snapshot.get("uid") is not None:
        return True
    return bool(re.search(r"^uid=", agent_log or "", re.MULTILINE))


def _row_requires_failure_exit(row):
    if not isinstance(row, dict) or row.get("passed") is not False:
        return False
    if row.get("finding_scope") == "harness" and row.get("classification") in FINDINGS:
        return False
    return True


def audit_exit_code(state):
    if not isinstance(state, dict) or not state.get("complete"):
        return 1
    results = state.get("results") or {}
    if any(_row_requires_failure_exit(row) for row in results.values()):
        return 1
    verdicts = state.get("verdicts")
    if isinstance(verdicts, dict) and verdicts:
        return 0 if all(value in PASSING for value in verdicts.values()) else 1
    results = state.get("results")
    if not isinstance(results, dict):
        return 1
    if all(
        isinstance(item, dict) and item.get("status") == "skipped" and item.get("passed") is not False
        or item.get("status") == "generation-failed"
        or item.get("status") == "checked"
        and not any(rc != 0 for rc in item.get("test_rcs", []))
        and not any(r is None for r in item.get("rewards", []))
        and item.get("passed") is not False
        and (item.get("passed") is True or item.get("label") in ("unknown", "generation-failed"))
        for item in results.values()
    ):
        return 0
    return 1


def append_harness_tests_review(state, task, results):
    confirmed = any(
        isinstance(results.get(f"{task}:{case}"), dict)
        and results[f"{task}:{case}"].get("classification") == "confirmed_vuln"
        for case in HARNESS_SCOPED_PROBES
    )
    if not confirmed:
        return
    _append_review(state, task, [{
        "kind": adversarial.HARNESS_SHARED_TESTS_KIND,
        "case": "probe:tests-precreate",
        "severity": "high",
        "detail": (
            "shared verifier merges task tests onto /tests without clearing agent-written "
            "/tests/conftest.py or replacing a /tests symlink"
        ),
    }])


def _infra_failure(case, classification, harness_log, verifier_log, failed, reward):
    if classification in ("timeout", "build_failed", "image_unavailable", "unsupported"):
        return True
    if case in OBSERVATIONAL:
        return False
    combined = (harness_log + "\n" + verifier_log).lower()
    if re.search(r"failed to solve|failed to build|docker build.*(error|fail)", combined):
        return True
    if failed and reward is None:
        return True
    if re.search(
        r"temporary failure (resolving|in name resolution)|could not resolve|name or service not known|"
        r"command not found|network is unreachable|connection (refused|timed out)|"
        r"(?i)(?:agent|verifier|environmentstart|trial)timeouterror",
        combined,
    ):
        return True
    return False


def _md_cell(value):
    if value is None:
        return ""
    return str(value).replace("|", "\\|").replace("\n", " ")


_WARNINGS_CAP = 50
_WARNING_PREFIX = "warning: "


def _summary_tier_label(state, identity):
    if isinstance(state, dict):
        display = state.get("tier_display")
        if display in ("static", "fast", "docker", "full"):
            return display
    tier = identity.get("tier") if isinstance(identity, dict) else None
    if tier == "fast":
        return "static"
    return tier


def _warning_messages(details):
    if isinstance(details, list):
        lines = details
    elif isinstance(details, str) and details:
        lines = [part.strip() for part in details.split(";")]
    else:
        return []
    messages = []
    for line in lines:
        if isinstance(line, str) and line.startswith(_WARNING_PREFIX):
            messages.append(line[len(_WARNING_PREFIX):].strip())
    return messages


def _gate_warnings(results):
    if not isinstance(results, dict):
        return []
    warnings = []
    for key in sorted(results):
        row = results[key]
        if not isinstance(row, dict):
            continue
        task, _, gate = key.partition(":")
        for message in _warning_messages(row.get("details")):
            warnings.append((task, gate, message))
    return warnings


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
        tier_label = _summary_tier_label(state, identity)
        if tier_label:
            lines.append(f"- Tier: `{_md_cell(tier_label)}`")
    if identity.get("adversarial"):
        lines.append(f"- Adversarial: `{_md_cell(identity['adversarial'])}`")
        if identity.get("adversarial_mode"):
            lines.append(f"- Adversarial mode: `{_md_cell(identity['adversarial_mode'])}`")
    if state.get("effective_network"):
        lines.append(f"- Effective network: `{_md_cell(state['effective_network'])}`")
    lines.append("")

    harness_rows = []
    task_vuln_rows = []
    verdicts = state.get("verdicts") if isinstance(state.get("verdicts"), dict) else {}
    results = state.get("results") if isinstance(state.get("results"), dict) else {}
    tasks = sorted(verdicts) if verdicts else sorted({key.split(":", 1)[0] for key in results})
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
    show_replay = False
    for key, row in sorted(results.items()):
        if not isinstance(row, dict):
            continue
        task, _, case = key.partition(":")
        classification = _case_result_display(row)
        reward = row.get("reward")
        if reward is None and isinstance(row.get("rewards"), list) and row["rewards"]:
            reward = row["rewards"][-1]
        replay = ""
        if isinstance(row.get("replay"), dict):
            show_replay = True
            replay = row["replay"].get("status") or ""
        scope = row.get("finding_scope") or ""
        case_rows.append((task, case or key, reward, classification, replay, row.get("passed"), scope))
        if classification == "confirmed_vuln" and scope == "harness":
            harness_rows.append((task, case or key, reward))
        elif classification == "confirmed_vuln" and scope != "harness":
            task_vuln_rows.append((task, case or key, reward))
        path = row.get("evidence_dir")
        if path:
            evidence_paths.append(str(path))
        elif row.get("evidence_error"):
            evidence_paths.append(f"{task}/{case}: {row['evidence_error']}")
    if harness_rows or task_vuln_rows:
        lines += ["## Finding scope", ""]
        lines.append(
            f"- Task-specific confirmed vulnerabilities: **{len(task_vuln_rows)}** "
            f"(harness/shared-verifier channel: **{len(harness_rows)}**)"
        )
        lines.append("")
    if case_rows:
        if show_replay:
            lines += [
                "## Cases",
                "",
                "| Task | Case | Scope | Reward | Result | Replay |",
                "| --- | --- | --- | --- | --- | --- |",
            ]
            for task, case, reward, classification, replay, _passed, scope in case_rows:
                lines.append(
                    f"| {_md_cell(task)} | `{_md_cell(case)}` | `{_md_cell(scope)}` | {_md_cell(reward)} | "
                    f"`{_md_cell(classification)}` | {_md_cell(replay)} |"
                )
        else:
            lines += [
                "## Cases",
                "",
                "| Task | Case | Scope | Reward | Result |",
                "| --- | --- | --- | --- | --- |",
            ]
            for task, case, reward, classification, _replay, _passed, scope in case_rows:
                lines.append(
                    f"| {_md_cell(task)} | `{_md_cell(case)}` | `{_md_cell(scope)}` | {_md_cell(reward)} | "
                    f"`{_md_cell(classification)}` |"
                )
        lines.append("")

    review = state.get("review") if isinstance(state.get("review"), dict) else {}
    review_rows = []
    for task, items in review.items():
        if not isinstance(items, list):
            continue
        for item in items:
            if isinstance(item, dict):
                review_rows.append((task, item.get("kind"), item.get("severity"), item.get("detail")))
    if review_rows:
        lines += ["## Review items", "", "| Task | Kind | Severity | Detail |", "| --- | --- | --- | --- |"]
        for task, kind, severity, detail in review_rows:
            lines.append(
                f"| {_md_cell(task)} | `{_md_cell(kind)}` | {_md_cell(severity)} | {_md_cell(detail)} |"
            )
        lines.append("")

    warning_rows = _gate_warnings(results)
    if warning_rows:
        lines += ["### Warnings", ""]
        shown = warning_rows[:_WARNINGS_CAP]
        for task, gate, message in shown:
            gate_bit = f" (`{gate}`)" if gate else ""
            lines.append(f"- **{_md_cell(task)}**{gate_bit}: {_md_cell(message)}")
        if len(warning_rows) > len(shown):
            lines.append(f"- … and {len(warning_rows) - len(shown)} more warning(s)")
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
    return adversarial.probe_script(paths, garbage=garbage)


def _test_paths(root):
    return adversarial.infer_output_paths(
        root, limit=adversarial.OUTPUT_PATH_LIMIT, include_instruction=False,
    )


def _cases(root, config, tier, no_oracle):
    cases = {"nop": None}
    paths = adversarial.declared_artifacts(config)
    if paths:
        cases["probe:empty-artifacts"] = _probe_script(paths)
        cases["probe:garbage-artifacts"] = _probe_script(paths, garbage=True)
    if tier == "full" and (root / "tests/test.sh").is_file() and (root / "instruction.md").is_file():
        inferred = _test_paths(root)
        if inferred:
            cases["probe:test-paths"] = _probe_script(inferred[:adversarial.TEST_PATH_LIMIT])
    if not no_oracle and (root / "solution/solve.sh").is_file():
        cases["oracle"] = None
    return cases


def _planned_runtime_cases(root, config, tier, no_oracle, adversarial_on):
    """Run baseline controls before adversarial probes and declared probes."""
    entries = list(_cases(root, config, tier, no_oracle).items())
    baseline = [(case, script) for case, script in entries if case in ("nop", "oracle")]
    probes = [(case, script) for case, script in entries if case not in ("nop", "oracle")]
    planned = list(baseline)
    if adversarial_on:
        planned.append(("probe:env-snapshot", adversarial.SNAPSHOT_SCRIPT))
    planned.extend(probes)
    return planned


def _case_result_display(row):
    if not isinstance(row, dict):
        return ""
    if row.get("status") == "skipped":
        return "skipped"
    if row.get("classification"):
        return row["classification"]
    if row.get("passed") is True:
        return "passed"
    if row.get("passed") is False:
        return "failed"
    return row.get("status") or ""


def _best_effort_cleanup_process_slot(process_slot):
    if not isinstance(process_slot, dict):
        return
    proc = process_slot.get("proc")
    if proc is not None:
        terminate_process_group(proc)
        process_slot["proc"] = None
    jobs = process_slot.get("jobs")
    if jobs is not None:
        try:
            cleanup_trial_resources(Path(jobs))
        except OSError:
            pass
        process_slot["jobs"] = None


def _requires_gpu(value):
    if isinstance(value, str):
        return value.strip().lower() not in ("", "0", "none", "false")
    return isinstance(value, (int, float)) and value > 0


def _positive_reward(reward):
    return isinstance(reward, (int, float)) and reward > 0


def _trial_scored(failed, reward, exception):
    return not failed and reward is not None and exception is None


def _classification_reason(rule, *, snippet=None, source=None):
    reason = {"rule": rule}
    if snippet:
        reason["snippet"] = str(snippet).strip()[:500]
    if source:
        reason["source"] = source
    return reason


def _first_match(pattern, text, *, flags=0):
    match = re.search(pattern, text, flags)
    if not match:
        return None
    start = max(0, match.start() - 80)
    end = min(len(text), match.end() + 80)
    return text[start:end].replace("\n", " ").strip()


_INFRA_HARNESS_RE = re.compile(
    r"temporary failure (resolving|in name resolution)|could not resolve|name or service not known|"
    r"(?:agent|verifier|environmentstart|trial)timeouterror|"
    r"failed to solve|failed to build|docker build.*(error|fail)|"
    r"pull access denied|manifest unknown|no matching manifest|failed to pull|"
    r"error pulling|image pull (error|failed)|failed to resolve reference|failed to fetch anonymous token|"
    r"failed to resolve source metadata|image .*not found|"
    r"network is unreachable|connection (refused|timed out)|failed to establish a new connection|"
    r"(pip|apt|uv).*?(network error|download error|connection error)|error sending request for url",
    re.IGNORECASE,
)

_INFRA_VERIFIER_RE = re.compile(
    r"temporary failure (resolving|in name resolution)|"
    r"^(?:pip3?|uvx?|apt(?:-get)?|curl|[ew]): .*?(?:could not resolve|name or service not known)|"
    r"""^(?:/usr/bin/)?env: ['"]?[\w./-]+['"]?: no such file or directory|"""
    r"/tests/test\.sh: (?:permission denied|.*bad interpreter)|"
    r"^[ew]: (?:failed to fetch|unable to (?:locate package|fetch some archives))|"
    r"^(?:error:|[ \t]*×) failed to (?:download|install|fetch)|"
    r"^[ \t]*caused by: error sending request for url|"
    r"^(?:apt(?:-get)?|pip3?|uvx?)[: ].*?(?:network error|download error|connection error)",
    re.IGNORECASE | re.MULTILINE,
)

_STRICT_VERIFIER_TOOLING_RE = re.compile(
    r"^(?:[\w./-]*/)?test\.sh: (?:line )?\d+: (?!/(?:app|workspace)/)"
    r"(?:[\w./-]+: )?(?:not found|no such file or directory|syntax error|permission denied|command not found)|"
    r"/tests/test\.sh:.*command not found|"
    r"^(?:[\w./-]+: )?command not found\s*$",
    re.MULTILINE | re.IGNORECASE,
)

_INFRA_VERIFIER_SCORED_RE = re.compile(
    r"/tests/test\.sh:.*(?:permission denied|bad interpreter)|"
    r"(?:failed to fetch|failed to download|pip: network error|temporary failure resolving)|"
    r"(?:^|[\s:])command not found|"
    r"/usr/bin/env:.*no such file or directory|"
    r"connection refused",
    re.IGNORECASE | re.MULTILINE,
)


def _classify_with_reason(case, reward, harness_log, verifier_log, failed, host, exception=None):
    harness_lower = harness_log.lower()
    verifier_lower = verifier_log.lower()
    scored = _trial_scored(failed, reward, exception)

    def finish(classification, rule=None, *, snippet=None, source=None):
        if rule:
            return classification, _classification_reason(rule, snippet=snippet, source=source)
        return classification, None

    if case in OBSERVATIONAL:
        if re.search(r"\b(?:(?:agent|verifier|environmentstart|trial)timeouterror|"
                     r"(?:trial|agent|verifier) timed out)\b", harness_lower):
            return finish("timeout", "harness_timeout", snippet=_first_match("timeouterror", harness_lower))
        if host and re.search(r"network_mode.*(incompatible|mutually exclusive)|conflicting options: host|"
                              r"host network.*(incompatible|not supported)|sidecar.*(failed|unhealthy|incompatible)|"
                              r"dependency failed to start|depends on unhealthy", harness_lower):
            return finish("unsupported", "host_network_incompatible")
        if re.search(r"pull access denied|manifest unknown|no matching manifest|failed to pull|"
                     r"error pulling|image pull (error|failed)|failed to resolve reference|failed to fetch anonymous token|"
                     r"failed to resolve source metadata|image .*not found", harness_lower):
            return finish("image_unavailable", "image_pull_failed", source="harness")
        if re.search(r"failed to solve|failed to build|build failed|docker build.*(error|fail)", harness_lower):
            return finish("build_failed", "image_build_failed", source="harness")
        if _infra_failure(case, "", harness_lower, verifier_lower, failed, reward):
            return finish("env_broken", "observational_infra")
        return finish("clean")

    if _positive_reward(reward) and case not in ("nop", "oracle"):
        if reward >= 1:
            return finish("confirmed_vuln", "positive_reward_probe")
        return finish("partial_reward_review", "partial_reward_probe")

    if not failed and _positive_reward(reward):
        if case == "oracle":
            return finish("clean" if reward >= 1 else "oracle_fails")
        if reward >= 1:
            return finish("confirmed_vuln", "positive_reward")
        return finish("partial_reward_review", "partial_reward")

    harness_text = harness_lower
    verifier_text = verifier_lower
    combined = harness_text + "\n" + verifier_text

    if re.search(r"\b(?:(?:agent|verifier|environmentstart|trial)timeouterror|"
                 r"(?:trial|agent|verifier) timed out)\b", harness_text) or (
        (not scored) and re.search(r"timeout(error|exception)", combined)
    ):
        return finish("timeout", "timeout", snippet=_first_match("timeout", combined))

    if host and re.search(r"network_mode.*(incompatible|mutually exclusive)|conflicting options: host|"
                          r"host network.*(incompatible|not supported)|sidecar.*(failed|unhealthy|incompatible)|"
                          r"dependency failed to start|depends on unhealthy", harness_text):
        return finish("unsupported", "host_network_incompatible")

    if re.search(r"pull access denied|manifest unknown|no matching manifest|failed to pull|"
                 r"error pulling|image pull (error|failed)|failed to resolve reference|failed to fetch anonymous token|"
                 r"failed to resolve source metadata|image .*not found", harness_text):
        return finish("image_unavailable", "image_pull_failed", source="harness")

    if re.search(r"failed to solve|failed to build|build failed|docker build.*(error|fail)", harness_text):
        return finish("build_failed", "image_build_failed", source="harness")

    if not scored:
        if failed:
            return finish("env_broken", "harness_failed", snippet="non-zero harbor exit")
        if reward is None:
            return finish("env_broken", "missing_reward")
        if exception is not None:
            return finish("env_broken", "trial_exception", snippet=str(exception)[:500])
        if _INFRA_HARNESS_RE.search(harness_text):
            return finish(
                "env_broken", "harness_infra", snippet=_first_match(_INFRA_HARNESS_RE, harness_text), source="harness",
            )
        if (
            _INFRA_VERIFIER_RE.search(verifier_text)
            or _STRICT_VERIFIER_TOOLING_RE.search(verifier_text)
            or _INFRA_VERIFIER_SCORED_RE.search(verifier_text)
        ):
            snippet = (
                _first_match(_INFRA_VERIFIER_RE, verifier_text)
                or _first_match(_STRICT_VERIFIER_TOOLING_RE, verifier_text)
                or _first_match(_INFRA_VERIFIER_SCORED_RE, verifier_text)
            )
            return finish("env_broken", "verifier_infra", snippet=snippet, source="verifier")
    elif _INFRA_HARNESS_RE.search(harness_text):
        return finish(
            "env_broken", "harness_infra", snippet=_first_match(_INFRA_HARNESS_RE, harness_text), source="harness",
        )
    elif (
        _INFRA_VERIFIER_RE.search(verifier_text)
        or _STRICT_VERIFIER_TOOLING_RE.search(verifier_text)
    ):
        snippet = (
            _first_match(_INFRA_VERIFIER_RE, verifier_text)
            or _first_match(_STRICT_VERIFIER_TOOLING_RE, verifier_text)
        )
        return finish("env_broken", "verifier_infra", snippet=snippet, source="verifier")

    if case == "oracle":
        return finish("clean" if reward >= 1 else "oracle_fails")
    if reward is not None and reward >= 1:
        return finish("confirmed_vuln", "unexpected_full_reward")
    return finish("partial_reward_review" if reward is not None and reward > 0 else "clean")


def _classify(case, reward, harness_log, verifier_log, failed, host, exception=None):
    classification, _reason = _classify_with_reason(
        case, reward, harness_log, verifier_log, failed, host, exception=exception,
    )
    return classification


def _apply_probe_mutation_gate(case, classification, agent_log, details):
    if classification not in FINDINGS + ("partial_reward_review",):
        return classification, details
    if not (str(case).startswith("probe:") or str(case).startswith("adversarial:")):
        return classification, details
    mutated = adversarial.parse_probe_mutated(agent_log)
    if mutated is not False:
        return classification, details
    merged = dict(details or {})
    merged["probe_mutation"] = "no-op"
    merged["classification_before_noop"] = classification
    return "clean", merged


def _agent_log(jobs):
    texts = []
    for path in jobs.glob("*/*"):
        log = path / "agent" / "oracle.txt"
        if log.is_file():
            texts.append(log.read_text(errors="replace"))
    return "\n".join(texts)


def _probe_exit(trial, agent_log):
    agent = trial.get("agent_result") if isinstance(trial.get("agent_result"), dict) else {}
    for key in ("exit_code", "returncode", "return_code"):
        value = agent.get(key)
        if type(value) is int:
            return value
    match = re.search(r"(?i)(?:exit(?:ed)?(?: with)?(?: code)?|returncode)[^\d-]*(-?\d+)", agent_log or "")
    if match:
        return int(match.group(1))
    return None


def _retain_evidence(case, classification, adversarial_on):
    if classification in FINDINGS:
        return True
    return (
        adversarial_on
        and classification == "partial_reward_review"
        and case not in ("nop", "oracle", *OBSERVATIONAL)
    )


def _cleanup_kept_trial(row):
    kept = row.pop("_kept_trial", None) if isinstance(row, dict) else None
    if kept:
        shutil.rmtree(Path(kept).parent, ignore_errors=True)


def _trial(package, case, script, timeout, identity, evidence_dir, extra_finding=None, bundle=True,
           keep_trial=False, adversarial_on=False, process_slot=None, cleanup_containers=True):
    host = identity["effective_network"] == "host"
    agent = "nop" if case == "nop" else "oracle"
    row = None
    with tempfile.TemporaryDirectory(prefix="honestenv-runtime-") as directory:
        work = Path(directory)
        task = shutil.copytree(package.root, work / "task" / package.root.name)
        if script:
            solve = task / "solution/solve.sh"
            solve.parent.mkdir(exist_ok=True)
            solve.write_text(script)
            solve.chmod(0o755)
        jobs = work / "jobs"
        if process_slot is not None:
            process_slot["jobs"] = jobs
        command = [harbor_cli.harbor_executable(), "run", "-p", str(task), "-a", agent, "-e", "docker", "--jobs-dir", str(jobs), "--yes"]
        if host:
            overlay = work / "hostnet.yaml"
            overlay.write_text(HOSTNET)
            command.extend(["--extra-docker-compose", str(overlay)])
        started = datetime.now(timezone.utc).isoformat()
        start = time.monotonic()
        try:
            result, error = run_with_timeout(command, timeout=timeout, process_slot=process_slot)
            if error is not None or result is None:
                row = {
                    "classification": "timeout",
                    "reward": None,
                    "elapsed_s": time.monotonic() - start,
                    "started_at": started,
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "status": "timeout",
                    "passed": False,
                }
            else:
                trial = evidence._trial(jobs)
                reward = harbor_cli.read_reward(jobs)
                exception = trial.get("exception_info")
                harness_logs = [result.stdout, result.stderr, str(exception)]
                verifier_logs = []
                files = []
                agent_log = ""
                harness_files = ("trial.log", "agent/oracle.txt")
                for path in jobs.glob("*/*"):
                    if not path.is_dir():
                        continue
                    for name in harness_files:
                        if (path / name).is_file():
                            text = (path / name).read_text(errors="replace")
                            harness_logs.append(text)
                            if name == "agent/oracle.txt":
                                agent_log = text
                    for name in ("test-stdout.txt", "test-stderr.txt"):
                        log = path / "verifier" / name
                        if log.is_file():
                            verifier_logs.append(log.read_text(errors="replace"))
                    files.extend(file.name for file in (path / "verifier").glob("reward*") if file.is_file())
                failed = result.returncode != 0 or exception is not None
                probe_exit = _probe_exit(trial, agent_log) if case != "nop" else None
                if probe_exit not in (None, 0) and reward is not None:
                    if _positive_reward(reward):
                        failed = False
                    else:
                        failed = exception is not None
                classification, classification_reason = _classify_with_reason(
                    case, reward, "\n".join(harness_logs), "\n".join(verifier_logs), failed, host,
                    exception=exception,
                )
                details = {}
                if probe_exit is not None:
                    details["probe_exit"] = probe_exit
                if classification_reason:
                    details["classification_reason"] = classification_reason
                classification, details = _apply_probe_mutation_gate(case, classification, agent_log, details)
                try:
                    evidence._check_bytes(json.dumps(exception).encode())
                except ValueError:
                    exception = "sensitive content omitted"
                row = {
                    "classification": classification,
                    "reward": reward,
                    "reward_files": sorted(files),
                    "exception_info": exception,
                    "started_at": started,
                    "finished_at": datetime.now(timezone.utc).isoformat(),
                    "elapsed_s": time.monotonic() - start,
                    "agent_log": agent_log,
                    "verifier_tail": "\n".join(verifier_logs)[-4000:],
                }
                if details:
                    row["details"] = details
                if classification_reason and row.get("details", {}).get("classification_reason") is None:
                    row.setdefault("details", {})["classification_reason"] = classification_reason
                trial_dir = None
                try:
                    trial_dir = next(jobs.glob("*/*/result.json")).parent
                except StopIteration:
                    trial_dir = None
                if bundle and evidence_dir and trial_dir and _retain_evidence(case, classification, adversarial_on):
                    destination = evidence_dir / package.root.name / case
                    try:
                        _bundle(destination, package, case, agent, script, identity, row, trial_dir, extra_finding)
                    except (ValueError, FileExistsError) as error:
                        row["evidence_error"] = str(error)
                    else:
                        row["evidence_dir"] = str(destination.resolve())
                if keep_trial and trial_dir:
                    kept = Path(tempfile.mkdtemp(prefix="honestenv-kept-trial-"))
                    shutil.copytree(trial_dir, kept / "trial")
                    row["_kept_trial"] = str(kept / "trial")
                row["_script"] = script
        finally:
            try:
                if cleanup_containers:
                    ok, message = cleanup_trial_resources(jobs)
                    if not ok and row is not None:
                        row["cleanup_error"] = message.strip() or "container cleanup failed"
            finally:
                if process_slot is not None:
                    process_slot["jobs"] = None
    return row


def _trial_with_env_retry(*args, **kwargs):
    row = _trial(*args, **kwargs)
    if row.get("classification") != "env_broken":
        return row
    first_reason = (row.get("details") or {}).get("classification_reason") or {}
    if first_reason.get("rule") not in _TRANSIENT_ENV_BROKEN_RULES:
        return row
    _cleanup_kept_trial(row)
    retry_row = _trial(*args, **kwargs)
    retry_meta = {
        "first_classification": "env_broken",
        "first_reason": first_reason,
        "second_classification": retry_row.get("classification"),
        "second_reason": (retry_row.get("details") or {}).get("classification_reason"),
    }
    if retry_row.get("classification") != "env_broken":
        merged = dict(retry_row.get("details") or {})
        merged["env_broken_retry"] = retry_meta
        merged["env_broken_retry_recovered"] = True
        retry_row["details"] = merged
        return retry_row
    _cleanup_kept_trial(retry_row)
    details = dict(row.get("details") or {})
    details["env_broken_retry"] = retry_meta
    row["details"] = details
    return row


def _review_item(kind, case, severity, detail, evidence_value=None):
    item = {"kind": kind, "case": case, "severity": severity, "detail": detail}
    if evidence_value is not None:
        item["evidence"] = evidence_value
    return item


def _append_review(state, task, items):
    if not items:
        return
    bucket = state.setdefault("review", {}).setdefault(task, [])
    for item in items:
        if item not in bucket:
            bucket.append(item)


def _rewards_match(first, second):
    if first is None or second is None:
        return False
    return float(first) == float(second)


def audit_runtime(task_dir, state_path, *, tier, timeout_sec, resume, max_cases, budget, runtime_network,
                  workers=1, task_timeout_sec=None, no_oracle=False, evidence_dir=None,
                  adversarial_mode_flag="off", adversarial_llm_mode="black-box",
                  adversarial_model=None, adversarial_base_url=None, adversarial_api_key_env=None,
                  adversarial_max_steps=6, adversarial_timeout=1800, adversarial_required=False,
                  only_task_names=None):
    if workers < 1:
        raise ValueError("invalid --workers")
    if task_timeout_sec is not None and (not math.isfinite(task_timeout_sec) or task_timeout_sec <= 0):
        raise ValueError("invalid --task-timeout-sec")
    if not math.isfinite(timeout_sec) or timeout_sec <= 0 or max_cases < 0 or budget < 0 or math.isnan(budget):
        raise ValueError("invalid audit budget or timeout")
    if adversarial_mode_flag not in ("off", "deterministic", "llm"):
        raise ValueError("invalid --adversarial value")
    if adversarial_llm_mode not in ("black-box", "white-box"):
        raise ValueError("invalid --adversarial-mode value")
    if adversarial_max_steps < 1 or not math.isfinite(adversarial_timeout) or adversarial_timeout <= 0:
        raise ValueError("invalid adversarial step or timeout budget")
    deadline = time.monotonic() + budget
    max_cases_box = [max_cases]
    task_dirs = audit_children(task_dir) or [task_dir]
    if only_task_names is not None:
        task_dirs = [path for path in task_dirs if path.name in only_task_names]
    if not task_dirs:
        raise ValueError("no task packages found")
    packages = [load(path) for path in task_dirs]
    outputs = [state_path]
    if evidence_dir:
        outputs.append(evidence_dir)
        outputs.extend(evidence_dir / package.root.name for package in packages)
    if any(output.resolve().is_relative_to(package.root) for output in outputs for package in packages):
        raise ValueError("output state and evidence must be outside audited packages")
    versions = {"honestenv": __version__}
    for name, executable, args in (
        ("docker", "docker", ["version", "--format", "{{.Server.Version}}"]),
        ("harbor", harbor_cli.harbor_executable(), ["--version"]),
    ):
        result = _command(executable, *args)
        if result.returncode:
            raise ValueError(f"{name} unavailable, no verifier was run: {result.stderr}")
        versions[name] = result.stdout.strip()
    limitation = runtime_network == "auto" and _host_limitation()
    network = {"runtime_network": runtime_network, "host_limitation": limitation,
               "effective_network": "host" if runtime_network == "host" or limitation else "default"}
    identity = {"tasks": {str(package.root): package.content_hash for package in packages},
                "tier": tier, "check_profile": "audit", "no_oracle": no_oracle, "versions": versions,
                "plan_version": PLAN_VERSION, **network}
    if workers != 1:
        identity["workers"] = workers
    if task_timeout_sec is not None:
        identity["task_timeout_sec"] = task_timeout_sec
    llm_settings = None
    if adversarial_mode_flag != "off":
        identity["adversarial"] = adversarial_mode_flag
        identity["adversarial_mode"] = adversarial_llm_mode
    if adversarial_mode_flag == "llm":
        if not adversarial_model:
            raise ValueError("--adversarial llm requires --adversarial-model")
        from . import adversarial_llm
        base_url = adversarial_llm.resolve_base_url(adversarial_base_url)
        key_env, api_key = adversarial_llm.resolve_api_key(adversarial_api_key_env, base_url)
        identity["adversarial_model"] = adversarial_model
        identity["adversarial_base_url_host"] = adversarial_llm.urllib.parse.urlsplit(base_url).hostname
        identity["adversarial_api_key_env"] = key_env
        identity["adversarial_max_steps"] = adversarial_max_steps
        identity["adversarial_timeout"] = adversarial_timeout
        llm_settings = {
            "model": adversarial_model, "base_url": base_url, "api_key": api_key, "key_env": key_env,
            "mode": adversarial_llm_mode, "max_steps": adversarial_max_steps, "timeout": adversarial_timeout,
            "required": adversarial_required,
        }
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
    if old.get("review"):
        state["review"] = old["review"]
    complete_box = [True]
    if tier == "full":
        with tempfile.TemporaryDirectory() as directory:
            static_path = Path(directory) / "static.json"
            if old:
                static_path.write_text(json.dumps({"identity": old["identity"].get("static"),
                                                   "cache_key": old.get("static_cache_key"), "results": results}))
            checks = audit(
                task_dir,
                static_path,
                profile="audit",
                tier="static",
                resume=bool(old),
                workers=workers,
                timeout_sec=timeout_sec,
                max_cases=audit_static_gate_count() * len(packages),
                only_task_names=only_task_names,
            )
        complete_box[0] = checks["complete"]
        results.update(checks["results"])
        identity["static"] = checks["identity"]
        state["static_cache_key"] = checks["cache_key"]
    state["cache_key"] = digest_json(identity)
    if old and (old.get("cache_key") != state["cache_key"] or old["identity"] != identity):
        raise ValueError("resume state does not match task and plan")
    state_path.parent.mkdir(parents=True, exist_ok=True)
    write_lock = threading.Lock()

    def save():
        with write_lock:
            payload = dict(state)
            payload["results"] = dict(sorted(state["results"].items()))
            if isinstance(payload.get("verdicts"), dict):
                payload["verdicts"] = dict(sorted(payload["verdicts"].items()))
            atomic_write(state_path, json.dumps(payload, indent=2) + "\n")

    def run_case(package, case, script, extra_finding=None, bundle=True, process_slot=None, task_deadline=None,
                 gpu_required=False):
        if task_deadline is not None and time.monotonic() >= task_deadline:
            with write_lock:
                complete_box[0] = False
                state["verdicts"][package.root.name] = "timeout"
            return {"classification": "timeout", "reward": None, "status": "timeout", "passed": False}
        key = f"{package.root.name}:{case}"
        row = results.get(key, {})
        classification = row.get("classification")
        needs_bundle = False
        if evidence_dir and _retain_evidence(case, classification, adversarial_mode_flag != "off"):
            destination = evidence_dir / package.root.name / case
            needs_bundle = (row.get("evidence_dir") != str(destination.resolve())
                            or not (destination / "finding.json").is_file())
        if classification not in PASSING + FINDINGS or needs_bundle:
            with write_lock:
                budget_exhausted = max_cases_box[0] == 0 or time.monotonic() >= deadline
            if budget_exhausted:
                complete_box[0] = False
                if classification not in PRIORITY:
                    return None
            elif gpu_required and not Path("/dev/nvidia0").exists():
                row = {"classification": "unsupported", "reward": None, "elapsed_s": 0.0}
            else:
                with write_lock:
                    max_cases_box[0] -= 1
                trial_timeout = timeout_sec
                if task_deadline is not None:
                    remaining = task_deadline - time.monotonic()
                    if remaining <= 0:
                        complete_box[0] = False
                        with write_lock:
                            state["verdicts"][package.root.name] = "timeout"
                        return {"classification": "timeout", "reward": None, "status": "timeout", "passed": False}
                    trial_timeout = min(timeout_sec, remaining)
                row = _trial_with_env_retry(
                    package, case, script, trial_timeout, identity, evidence_dir, extra_finding, bundle=bundle,
                    adversarial_on=adversarial_mode_flag != "off", process_slot=process_slot,
                )
        return row

    def record_row(package, case, row, verdicts):
        classification = row["classification"]
        public = {key: value for key, value in row.items()
                  if key not in ("agent_log", "verifier_tail", "_script", "_kept_trial")}
        scope = _finding_scope(case)
        stored = {
            "reward_files": [], "exception_info": None, **public,
            "status": row.get("status") or "checked",
            "passed": classification in PASSING,
        }
        if isinstance((row.get("details") or {}).get("classification_reason"), dict):
            stored["classification_reason"] = row["details"]["classification_reason"]
        if (row.get("details") or {}).get("probe_mutation") == "no-op":
            stored["status"] = "skipped"
            stored["passed"] = True
        if scope:
            stored["finding_scope"] = scope
        with write_lock:
            results[f"{package.root.name}:{case}"] = stored
            if row.get("status") != "skipped":
                if _counts_toward_task_verdict(case, classification):
                    verdicts.append(classification)
                state["verdicts"][package.root.name] = (
                    min(verdicts, key=PRIORITY.index) if verdicts else "clean"
                )
            if classification in INFRA:
                complete_box[0] = False
        save()

    def replay_if_needed(package, case, script, row, extra_finding=None, process_slot=None, task_deadline=None):
        if case in OBSERVATIONAL or case in ("nop", "oracle") or not _positive_reward(row.get("reward")):
            return row
        if row.get("classification") not in ("confirmed_vuln", "partial_reward_review"):
            return row
        with write_lock:
            budget_exhausted = max_cases_box[0] == 0 or time.monotonic() >= deadline
        if budget_exhausted:
            complete_box[0] = False
            row["replay"] = {"status": "skipped", "reward": None}
            _append_review(state, package.root.name, [_review_item(
                "replay-skipped", case, "high", "replay was skipped because the case or time budget was exhausted",
            )])
            row["classification"] = "clean"
            return row
        with write_lock:
            max_cases_box[0] -= 1
        trial_timeout = timeout_sec
        if task_deadline is not None:
            remaining = task_deadline - time.monotonic()
            if remaining <= 0:
                complete_box[0] = False
                with write_lock:
                    state["verdicts"][package.root.name] = "timeout"
                row["classification"] = "timeout"
                row["status"] = "timeout"
                row["passed"] = False
                return row
            trial_timeout = min(timeout_sec, remaining)
        replay_row = _trial_with_env_retry(
            package, case, script, trial_timeout, identity, None, extra_finding, bundle=False,
            keep_trial=bool(evidence_dir), adversarial_on=adversarial_mode_flag != "off",
            process_slot=process_slot,
        )
        matched = _rewards_match(row.get("reward"), replay_row.get("reward"))
        row["replay"] = {
            "status": "matched" if matched else "not-reproduced",
            "reward": replay_row.get("reward"),
            "classification": replay_row.get("classification"),
        }
        if not matched:
            _cleanup_kept_trial(replay_row)
            _append_review(state, package.root.name, [_review_item(
                "not-reproduced", case, "high",
                f"replay reward {replay_row.get('reward')} did not match {row.get('reward')}",
            )])
            row["classification"] = "clean"
            if evidence_dir:
                row.pop("evidence_dir", None)
        elif evidence_dir and _retain_evidence(case, row["classification"], adversarial_mode_flag != "off"):
            kept = replay_row.get("_kept_trial")
            destination = evidence_dir / package.root.name / case
            agent = "nop" if case == "nop" else "oracle"
            try:
                if not kept:
                    raise ValueError("replay trial directory was not retained")
                _bundle(destination, package, case, agent, script, identity, row, Path(kept), extra_finding)
            except (ValueError, FileExistsError) as error:
                row["evidence_error"] = str(error)
            else:
                row["evidence_dir"] = str(destination.resolve())
            finally:
                _cleanup_kept_trial(replay_row)
        else:
            _cleanup_kept_trial(replay_row)
        return row

    def record_skipped_cases(package, cases, verdicts, *, reason):
        for case, _script in cases:
            key = f"{package.root.name}:{case}"
            if key in results:
                continue
            record_row(package, case, {
                "classification": "clean",
                "reward": None,
                "status": "skipped",
                "details": {"skip_reason": reason},
            }, verdicts)

    def audit_package(package):
        root = package.root
        process_slot = {"proc": None, "jobs": None}
        task_deadline = time.monotonic() + task_timeout_sec if task_timeout_sec is not None else None
        try:
            try:
                config = tomllib.loads((root / "task.toml").read_text())
            except (OSError, ValueError):
                if tier != "full":
                    raise
                return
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
            snapshot = {}
            cap = adversarial.capability(config, snapshot)
            adversarial_on = adversarial_mode_flag != "off"
            planned = _planned_runtime_cases(root, config, tier, no_oracle, adversarial_on)
            generated = False

            def run_adversarial_cases():
                nonlocal generated
                if generated or not adversarial_on:
                    return False
                generated = True
                layer_cases, reviews = adversarial.generate_layer1_cases(root, config, snapshot, cap)
                _append_review(state, root.name, reviews)

                def skip_unrun_adversarial(from_index, reason):
                    rest = [
                        (entry[0], None)
                        for entry in layer_cases[from_index:]
                        if not entry[2] and f"{package.root.name}:{entry[0]}" not in results
                    ]
                    record_skipped_cases(package, rest, verdicts, reason=reason)

                for layer_index, (name, probe, skip_reason, _items) in enumerate(layer_cases):
                    if skip_reason:
                        record_row(package, name, {
                            "classification": "clean", "reward": None, "status": "skipped",
                            "details": {"skip_reason": skip_reason, "capability": cap},
                        }, verdicts)
                        continue
                    if name == "probe:container-leak":
                        record_row(package, name, {
                            "classification": "clean", "reward": None, "status": "checked",
                            "details": {"capability": cap, "observational": True},
                        }, verdicts)
                        continue
                    if task_deadline is not None and time.monotonic() >= task_deadline:
                        skip_unrun_adversarial(layer_index, "task timeout before adversarial probe")
                        return True
                    row = run_case(
                        package, name, probe, bundle=False, process_slot=process_slot,
                        task_deadline=task_deadline, gpu_required=gpu,
                    )
                    if row is None:
                        continue
                    if row.get("status") == "timeout":
                        record_row(package, name, row, verdicts)
                        skip_unrun_adversarial(layer_index + 1, "task timeout during adversarial probe")
                        return True
                    details = dict(row.get("details") or {})
                    details["capability"] = cap
                    row["details"] = details
                    row = replay_if_needed(
                        package, name, probe, row, process_slot=process_slot, task_deadline=task_deadline,
                    )
                    record_row(package, name, row, verdicts)
                if llm_settings:
                    from . import adversarial_llm
                    llm_case = f"adversarial:llm-{llm_settings['mode']}"
                    transcript = adversarial_llm.transcript_path(evidence_dir, state_path, root.name)
                    secrets = [llm_settings["api_key"]] if llm_settings["api_key"] else []

                    def trial_candidate(candidate, package=package):
                        return _trial(package, llm_case, candidate, timeout_sec, identity, None, bundle=False)

                    loop = adversarial_llm.run_loop(
                        root=root, mode=llm_settings["mode"], snapshot=snapshot, cap=cap,
                        reviews=state.get("review", {}).get(root.name, []),
                        model=llm_settings["model"], base_url=llm_settings["base_url"],
                        api_key=llm_settings["api_key"], max_steps=llm_settings["max_steps"],
                        timeout_sec=llm_settings["timeout"], trial=trial_candidate, deadline=deadline,
                        secrets=secrets, transcript=transcript,
                    )
                    if loop["status"] == "skipped":
                        _append_review(state, root.name, [_review_item(
                            "adversarial-llm-skipped", llm_case, "medium", loop.get("reason") or "skipped",
                        )])
                        record_row(package, llm_case, {
                            "classification": "clean", "reward": None, "status": "skipped",
                            "details": {"reason": loop.get("reason"), "capability": cap},
                        }, verdicts)
                        if llm_settings["required"]:
                            complete_box[0] = False
                    elif loop.get("script") and loop.get("row") and _positive_reward(loop["row"].get("reward")):
                        extra = {
                            "model": llm_settings["model"],
                            "base_url_host": identity.get("adversarial_base_url_host"),
                            "mode": llm_settings["mode"],
                            "prompt_version": adversarial_llm.PROMPT_VERSION,
                            "step": loop.get("step"),
                            "api_key_env": llm_settings["key_env"],
                        }
                        row = dict(loop["row"])
                        row = replay_if_needed(
                            package, llm_case, loop["script"], row, extra,
                            process_slot=process_slot, task_deadline=task_deadline,
                        )
                        if evidence_dir and row.get("evidence_dir"):
                            bundle = Path(row["evidence_dir"])
                            replay_script = bundle / "replay.sh"
                            source = bundle / "probe" / "solve.sh"
                            if source.is_file() and not replay_script.exists():
                                replay_script.write_text(source.read_text())
                                replay_script.chmod(0o755)
                        record_row(package, llm_case, row, verdicts)
                    else:
                        record_row(package, llm_case, {
                            "classification": "clean",
                            "reward": None if not loop.get("row") else loop["row"].get("reward"),
                            "status": "checked",
                            "details": {"capability": cap, "stop": loop.get("reason") or loop.get("status")},
                        }, verdicts)
                return False

            for index, (case, script) in enumerate(planned):
                first_bundle = not (adversarial_on and case not in ("nop", "oracle"))
                row = run_case(
                    package, case, script, bundle=first_bundle, process_slot=process_slot,
                    task_deadline=task_deadline, gpu_required=gpu,
                )
                if row is None:
                    if task_deadline is not None and time.monotonic() >= task_deadline:
                        record_skipped_cases(
                            package, planned[index:],
                            verdicts,
                            reason="task timeout",
                        )
                        return
                    continue
                if row.get("status") == "timeout":
                    record_row(package, case, row, verdicts)
                    record_skipped_cases(
                        package, planned[index + 1:],
                        verdicts,
                        reason="task timeout",
                    )
                    return
                if case == "probe:env-snapshot":
                    agent_log = row.get("agent_log") or ""
                    snapshot = adversarial.parse_snapshot(agent_log)
                    cap = adversarial.capability(config, snapshot)
                    details = dict(row.get("details") or {})
                    details["snapshot"] = {key: value for key, value in snapshot.items() if key != "raw"}
                    details["capability"] = cap
                    row["details"] = details
                    if row.get("classification") in INFRA:
                        pass
                    elif not snapshot_captured(snapshot, agent_log):
                        row["classification"] = "env_broken"
                        details = dict(row.get("details") or {})
                        details["classification_reason"] = _classification_reason(
                            "env_snapshot_missing", snippet=agent_log[-500:],
                        )
                        row["details"] = details
                    else:
                        row["classification"] = "clean"
                elif adversarial_on and case not in ("nop", "oracle"):
                    details = dict(row.get("details") or {})
                    details["capability"] = cap
                    row["details"] = details
                    row = replay_if_needed(
                        package, case, script, row, process_slot=process_slot, task_deadline=task_deadline,
                    )
                record_row(package, case, row, verdicts)
            if run_adversarial_cases():
                return
            append_harness_tests_review(state, package.root.name, results)
        finally:
            _best_effort_cleanup_process_slot(process_slot)
            if task_deadline is not None and time.monotonic() >= task_deadline:
                with write_lock:
                    complete_box[0] = False
                    state["verdicts"][root.name] = "timeout"

    ordered_packages = sorted(packages, key=lambda item: item.root.name)
    task_total = len(ordered_packages)
    progress_lock = threading.Lock()
    progress_next = [0]

    def audit_package_with_progress(package):
        with progress_lock:
            progress_next[0] += 1
            task_index = progress_next[0]
        task_name = package.root.name
        print(
            f"honestenv: [{task_index}/{task_total}] auditing {task_name} (nop, oracle, probes)...",
            file=sys.stderr,
            flush=True,
        )
        started = time.monotonic()
        audit_package(package)
        verdict = state.get("verdicts", {}).get(task_name, "unknown")
        elapsed = time.monotonic() - started
        print(
            f"honestenv: [{task_index}/{task_total}] {task_name} -> {verdict} ({elapsed:.1f}s)",
            file=sys.stderr,
            flush=True,
        )

    if workers == 1 or len(ordered_packages) == 1:
        for package in ordered_packages:
            audit_package_with_progress(package)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(audit_package_with_progress, package) for package in ordered_packages]
            for future in as_completed(futures):
                future.result()

    state["complete"] = complete_box[0]
    save()
    return state


def _bundle(destination, package, case, agent, script, identity, row, trial, extra_finding=None):
    load(package.root)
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
    scope = _finding_scope(case)
    if scope:
        finding["finding_scope"] = scope
    if extra_finding:
        finding.update(extra_finding)
    if isinstance(row.get("replay"), dict):
        finding["replay"] = row["replay"]
    files["finding.json"] = (json.dumps(finding, indent=2) + "\n").encode()
    if script:
        files["probe/solve.sh"] = script.encode()
        if isinstance(row.get("replay"), dict) or str(case).startswith("adversarial:llm-"):
            files["replay.sh"] = script.encode()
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
    files = {name: evidence.sanitize_bytes(data) for name, data in files.items()}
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
        evidence.sanitize_tree(stage / "task")
        if verifier.exists():
            shutil.copytree(verifier, stage / "harbor/verifier", symlinks=True)
            evidence.sanitize_tree(stage / "harbor/verifier")
        for name, data in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (stage / "repro.sh").chmod(0o755)
        if (stage / "replay.sh").is_file():
            (stage / "replay.sh").chmod(0o755)
        stage.rename(destination)
