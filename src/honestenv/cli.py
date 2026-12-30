import argparse
import contextlib
import hashlib
import json
import os
import shutil
import sys
import tempfile
import tomllib
from datetime import datetime, timezone
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from . import __version__
from .evidence import replay, run_case
from .freeze import digest_json
from .gates.baseline import check_baseline
from .gates.audit_profile import check_audit_baseline, check_audit_lint
from .gates.reward_contract import check_reward_contract
from .gates.verifier_false_negative import check_verifier_false_negative
from .gates.lint import check_lint
from .gates.run import check_agent
from .gates.schema import check_schema
from .package import content_hash, load, permissions
from .reporting.git_tasks import changed_task_dirs, is_multi_task_benchmark, list_task_dirs
from .reporting.check_markdown import render_check_markdown
from .reporting.github_annotations import (
    emit_check_annotations,
    emit_rl_gate_annotations,
    emit_state_annotations,
    emit_trace_annotations,
)
from .reporting.sarif import (
    build_sarif_from_audit_state,
    build_sarif_from_check_reports,
    build_sarif_from_trace_report,
    write_sarif,
)
from .runner import audit, audit_children, load_audit_task
from .profile import profile_identity, quality_profile
from .scaffold import init_task
from .types import CheckReport, GateReport, TaskPackage


def _require_task_dir(task_dir: Path) -> None:
    """Fail fast with a usable message when check targets a non-task path."""
    if not task_dir.exists():
        raise ValueError(f"task directory does not exist: {task_dir}")
    if not task_dir.is_dir():
        raise ValueError(f"task path is not a directory: {task_dir}")
    if (task_dir / "task.toml").is_file() or (task_dir / "instruction.md").is_file():
        return
    children = [
        path.name for path in sorted(task_dir.iterdir())
        if path.is_dir() and ((path / "task.toml").is_file() or (path / "instruction.md").is_file())
    ]
    if children:
        raise ValueError(
            f"{task_dir} is a folder of tasks ({', '.join(children[:3])}"
            f"{', ...' if len(children) > 3 else ''}), not a single task; check one task "
            f"(for example `honestenv check {task_dir / children[0]} --static-only`), "
            "run `honestenv test-gates` from the repository root, or audit the folder "
            "with `honestenv check <folder> --profile audit --static-only`"
        )
    raise ValueError(
        f"not a task directory: {task_dir} (no task.toml or instruction.md); "
        "create a task with `honestenv init org/task`, then check tasks/<task>"
    )


def check_task(
    task_dir: Path,
    *,
    static_only: bool = False,
    profile: str = "factory",
    oracle_variants: bool = False,
    variant_repeats: int = 3,
    variant_runner=None,
) -> CheckReport:
    if profile == "audit":
        package, schema = load_audit_task(task_dir)
        if not schema.passed:
            return _print_report(package, [schema])
    else:
        _require_task_dir(task_dir)
        package = load(task_dir)
    original_permissions = permissions(package)
    if profile == "audit":
        gates = [
            schema,
            check_audit_lint(package),
            check_audit_baseline(package),
            check_reward_contract(package, profile="audit"),
            check_verifier_false_negative(package, profile="audit"),
        ]
    else:
        gates = [
            check_schema(package),
            check_lint(package),
            check_baseline(package),
            check_reward_contract(package, profile="factory"),
            check_verifier_false_negative(package, profile="factory"),
        ]
    if not static_only and (profile == "factory" or all(gate.passed for gate in gates)):
        gates.extend([
            check_agent(package, agent="oracle", expected_reward=1.0),
            check_agent(package, agent="nop", expected_reward=0.0),
        ])
    if oracle_variants and not static_only and all(gate.passed for gate in gates):
        from .oracle_variants import CopyVariantRunner, check_oracle_variants_gate, harbor_oracle_reward

        runner = variant_runner
        if runner is None:
            runner = CopyVariantRunner(package, baseline_runner=harbor_oracle_reward)
        gates.append(check_oracle_variants_gate(package, runner, variant_repeats=variant_repeats))
    if content_hash(package) != package.content_hash or permissions(package) != original_permissions:
        raise ValueError("task content changed during checks")
    return _print_report(package, gates)


def _print_report(package: TaskPackage, gates: list[GateReport]) -> CheckReport:
    report = CheckReport(package, gates, all(gate.passed for gate in gates))
    print(f"{package.root}: {'passed' if report.passed else 'failed'}")
    for gate in gates:
        print(f"  {gate.name}: {'passed' if gate.passed else 'failed'} - {gate.details}")
    return report


def is_sha256(value) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _task_roots(task_dir: Path) -> list[Path]:
    if (task_dir / "task.toml").is_file() or (task_dir / "instruction.md").is_file():
        return [task_dir]
    if task_dir.is_dir():
        return sorted(
            path for path in task_dir.iterdir()
            if path.is_dir() and ((path / "task.toml").is_file() or (path / "instruction.md").is_file())
        )
    return []


def _write_empty_audit_state(path: Path, task_dir: Path, *, profile: str, tier: str, changed_since: str) -> dict:
    from .reporting.git_tasks import list_task_dirs

    identity = {
        "tasks": {},
        "tier": tier,
        "version": __version__,
        "plan_version": "2",
        "profile": profile_identity(),
        "changed_since": changed_since,
        "selected_tasks": [],
    }
    if profile == "audit":
        identity["check_profile"] = profile
    state = {
        "identity": identity,
        "cache_key": digest_json(identity),
        "results": {},
        "complete": True,
        **({"tier_display": tier} if tier in ("static", "fast") else {}),
        "skipped": {
            "reason": "no_tasks_changed",
            "benchmark_dir": str(task_dir.resolve()),
            "known_tasks": [str(path.resolve()) for path in list_task_dirs(task_dir)],
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    return state


def _emit_audit_reporting(
    state: dict,
    *,
    sarif_path: Path | None,
    github_annotations: bool,
) -> None:
    if sarif_path is not None:
        write_sarif(sarif_path, build_sarif_from_audit_state(state))
    if github_annotations:
        emit_state_annotations(state)


def _emit_check_reporting(
    reports: list[CheckReport],
    *,
    sarif_path: Path | None,
    github_annotations: bool,
) -> None:
    if sarif_path is not None:
        write_sarif(sarif_path, build_sarif_from_check_reports(reports))
    if github_annotations:
        emit_check_annotations(reports)


def _reject_summary_inside_tasks(task_dir: Path, summary_md: Path) -> None:
    summary = summary_md.resolve()
    for root in _task_roots(task_dir) or [task_dir]:
        if summary.is_relative_to(root.resolve()):
            raise ValueError("summary markdown must be outside audited packages")


def _write_audit_summary(path: Path | None, state, *, error=None, evidence_dir=None) -> None:
    if path is None:
        return
    from .runtime_audit import render_summary_markdown
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        render_summary_markdown(state, error=error, evidence_dir=evidence_dir),
        encoding="utf-8",
    )


def read_manifest(dataset: Path) -> dict:
    path = dataset / "dataset-manifest.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or set(manifest) != {"tasks"} or not isinstance(manifest["tasks"], dict):
            raise ValueError("expected an object with a tasks object")
        legacy_keys = {"content_sha256", "schema_version", "checked_at", "honestenv_version"}
        new_keys = legacy_keys | {"spec_sha256", "harbor_version", "quality_profile", "check_sha256", "evidence_sha256", "result"}
        for name, entry in manifest["tasks"].items():
            if not isinstance(name, str) or name in ("", ".", "..") or Path(name).name != name or "\\" in name:
                raise ValueError("invalid task directory name")
            if not isinstance(entry, dict):
                raise ValueError(f"invalid entry for {name}")
            keys = set(entry)
            if keys != legacy_keys and keys != new_keys:
                expected = new_keys if keys & (new_keys - legacy_keys) else legacy_keys
                fields = ", ".join(sorted(keys ^ expected))
                raise ValueError(f"invalid entry for {name}: missing or unexpected fields: {fields}")
            for field in legacy_keys:
                if not isinstance(entry[field], str) or not entry[field]:
                    raise ValueError(f"invalid {field} for {name}")
            if not is_sha256(entry["content_sha256"]):
                raise ValueError(f"invalid content_sha256 for {name}")
            timestamp = entry["checked_at"]
            if not timestamp.endswith("Z") or datetime.fromisoformat(timestamp[:-1] + "+00:00").utcoffset() != timezone.utc.utcoffset(None):
                raise ValueError(f"invalid check timestamp for {name}")
            if keys == new_keys:
                for field in ("spec_sha256", "check_sha256", "evidence_sha256"):
                    if not is_sha256(entry[field]):
                        raise ValueError(f"invalid {field} for {name}")
                if not isinstance(entry["harbor_version"], str) or not entry["harbor_version"]:
                    raise ValueError(f"invalid harbor_version for {name}")
                profile = entry["quality_profile"]
                if (not isinstance(profile, dict) or set(profile) != {"name", "version", "digest"}
                        or not isinstance(profile["name"], str) or not profile["name"]
                        or type(profile["version"]) is not int or profile["version"] < 1
                        or not is_sha256(profile["digest"])):
                    raise ValueError(f"invalid quality_profile for {name}")
                if entry["result"] != "passed":
                    raise ValueError(f"invalid result for {name}")
        return manifest
    except (OSError, ValueError) as error:
        raise ValueError(f"invalid or missing manifest {path}: {error}") from error


def verify_pack(dataset: Path) -> None:
    manifest = read_manifest(dataset)
    for name, entry in manifest["tasks"].items():
        task = dataset / name
        package = load(task)
        with (task / "task.toml").open("rb") as task_file:
            schema_version = tomllib.load(task_file)["schema_version"]
        if schema_version != entry["schema_version"]:
            raise ValueError(f"schema version mismatch for {name}")
        if package.content_hash != entry["content_sha256"]:
            raise ValueError(f"content hash mismatch for {name}")
        if "spec_sha256" in entry and hashlib.sha256((task / "task.toml").read_bytes()).hexdigest() != entry["spec_sha256"]:
            raise ValueError(f"spec_sha256 mismatch for {name}")
    for task in dataset.iterdir():
        if task.is_dir() and (task / "task.toml").is_file() and task.name not in manifest["tasks"]:
            raise ValueError(f"unlisted task directory: {task.name}")
    print(f"{dataset}: verified")


def run() -> int:
    parser = argparse.ArgumentParser(
        prog="honestenv",
        description=(
            "Deterministic QA and anti-reward-hacking audits for Harbor and "
            "Terminal-Bench agent evaluation tasks."
        ),
        epilog=(
            "examples:\n"
            "  honestenv init my-org/my-task                 create a task skeleton (no Docker)\n"
            "  honestenv check tasks/my-task --static-only   static gates only (no Docker)\n"
            "  honestenv audit path/to/tasks --profile audit --tier full --out state.json\n"
            "  honestenv audit-traces path/to/harbor-job --md traces.md\n"
            "  honestenv rl-gate path/to/rollouts.jsonl\n"
            "\n"
            "Run `honestenv <command> --help` for command options. "
            "Quickstart: https://github.com/EZfan/honestenv#quickstart"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-V", "--version", action="version", version=f"honestenv {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser(
        "init", help="Create a task scaffold in tasks/<task>",
        description="Create tasks/<task> in the current directory. An existing empty directory is allowed; a non-empty directory requires --force.",
    )
    init_parser.add_argument("name", metavar="org/task", help="Harbor name org/task; each part starts with an ASCII letter or digit and contains only letters, digits, dots, hyphens, or underscores, without ..")
    init_parser.add_argument("--force", action="store_true", help="Overwrite scaffold files in an existing task directory")

    check_parser = subparsers.add_parser(
        "check", help="Check a task directory",
        description=(
            "Run schema, lint, factory-policy, reward-contract and verifier gates on one "
            "task. Without --static-only, also run Docker oracle/nop trials. "
            "--profile audit accepts an external task or a folder of tasks."
        ),
    )
    check_parser.add_argument("task_dir", type=Path, help="Task directory containing task.toml (or a folder of tasks with --profile audit)")
    check_parser.add_argument("--out", type=Path, help="Write the JSON check report to this path")
    check_parser.add_argument("--profile", choices=("factory", "audit"), default="factory",
                              help="factory: tasks you author (default); audit: external Harbor/Terminal-Bench tasks")
    check_parser.add_argument("--static-only", action="store_true", help="Run static gates only; skip Docker oracle/nop trials")
    check_parser.add_argument("--sarif", type=Path, metavar="PATH", help="Write SARIF 2.1.0 results to PATH")
    check_parser.add_argument("--md", type=Path, metavar="PATH", help="Write Markdown summary to PATH")
    check_parser.add_argument(
        "--changed-since",
        metavar="GIT_REF",
        help="Check only task directories with paths changed since the merge-base of HEAD and GIT_REF",
    )
    check_parser.add_argument(
        "--github-annotations",
        action="store_true",
        help="Emit GitHub Actions workflow commands for findings (stdout)",
    )
    check_parser.add_argument(
        "--oracle-variants",
        action="store_true",
        help="Run deterministic oracle verifier sensitivity variants after runtime oracle/nop checks",
    )
    check_parser.add_argument(
        "--variant-repeats",
        type=int,
        default=3,
        help="Oracle variant repeats per variant (minimum 3; used with --oracle-variants)",
    )

    stress_parser = subparsers.add_parser(
        "stress",
        help="Resource envelope and concurrency stress audit for one task",
    )
    stress_parser.add_argument("task_path", type=Path)
    stress_parser.add_argument(
        "--envelopes",
        default="1x,3x,host-pressure",
        help="Comma-separated envelopes: 1x, 3x, host-pressure",
    )
    stress_parser.add_argument("--repeats", type=int, default=3)
    stress_parser.add_argument("--workers", type=int, default=2)
    stress_parser.add_argument("--format", choices=("json", "markdown"), default="markdown")
    stress_parser.add_argument("--out", type=Path)
    stress_parser.add_argument("--json-report", type=Path)
    stress_parser.add_argument("--dry-run", action="store_true")
    stress_parser.add_argument("--plan-only", action="store_true")

    test_parser = subparsers.add_parser(
        "test-gates", help="Check every task in tasks/",
        description="Run `check` on every task directory under ./tasks (run from the repository root).",
    )
    test_parser.add_argument("--static-only", action="store_true", help="Run static gates only; skip Docker oracle/nop trials")

    pack_parser = subparsers.add_parser("pack", help="Copy a passing task into a dataset")
    pack_parser.add_argument("task_dir", type=Path)
    pack_parser.add_argument("--into", type=Path, required=True)

    verify_parser = subparsers.add_parser("verify-pack", help="Verify a dataset manifest and its tasks")
    verify_parser.add_argument("dataset_dir", type=Path)

    evidence_parser = subparsers.add_parser("evidence-run", help="Run one case and optionally retain its evidence")
    evidence_parser.add_argument("task_dir", type=Path)
    evidence_parser.add_argument("--out", type=Path, required=True)
    evidence_parser.add_argument("--agent", choices=("oracle", "nop"), required=True)
    evidence_parser.add_argument("--expected", choices=("must_pass", "must_fail", "unknown"), required=True)
    evidence_parser.add_argument("--confirmed-defect", action="store_true")

    replay_parser = subparsers.add_parser("replay", help="Replay one retained case")
    replay_parser.add_argument("pack", type=Path)

    profile_parser = subparsers.add_parser("profile", help="Print the versioned audit quality profile")
    profile_parser.add_argument("--digest", action="store_true", help="Print only the profile digest")

    card_parser = subparsers.add_parser("card", help="Write the machine-readable quality card of a frozen pack")
    card_parser.add_argument("pack_dir", type=Path)
    card_parser.add_argument("--out", type=Path, required=True)
    card_parser.add_argument("--purpose", choices=("reference", "qa-challenge", "public-eval", "training"), required=True)
    card_parser.add_argument("--audit", type=Path, action="append", default=[])
    card_parser.add_argument("--trials", type=Path)
    card_parser.add_argument("--notes", type=Path)
    card_parser.add_argument("--markdown", type=Path)

    audit_parser = subparsers.add_parser(
        "audit", help="Run a bounded, resumable audit",
        description=(
            "Audit one task or a folder of tasks and write resumable state JSON. "
            "--tier static needs no Docker; docker/full run Harbor trials in Docker."
        ),
    )
    audit_parser.add_argument("task_dir", type=Path, help="Task directory, or folder containing task directories")
    audit_parser.add_argument("--profile", choices=("factory", "audit"), default="factory",
                              help="factory: tasks you author (default); audit: external Harbor/Terminal-Bench tasks")
    audit_parser.add_argument("--out", type=Path,
                              help="Write audit state JSON to this path (required for --profile factory)")
    audit_parser.add_argument("--json", type=Path, metavar="PATH",
                              help="Write audit state JSON to PATH (for --profile audit without --out)")
    audit_parser.add_argument("--tier", choices=("fast", "static", "docker", "full"), default=None,
                              help="static/fast: static gates only; docker: Harbor trials; full: both "
                              "(default: static for --profile audit, static for factory)")
    audit_parser.add_argument("--workers", type=int, default=1,
                              help="Concurrent tasks or cases (factory Docker/full); audit runtime task parallelism")
    audit_parser.add_argument("--max-cases", type=int, default=1000)
    audit_parser.add_argument("--timeout-sec", "--timeout", type=float,
                              help="Seconds (factory 60, external static 3600, external Harbor trial 300)")
    audit_parser.add_argument("--task-timeout-sec", type=float,
                              help="Per-task wall-clock cap for --profile audit --tier docker or full")
    audit_parser.add_argument("--runtime-network", choices=("default", "auto", "host"), default="default",
                              help="Keep Harbor networking by default. Auto may select host networking after a DNS check")
    audit_parser.add_argument("--no-oracle", action="store_true", help="Skip the reference solution trial")
    audit_parser.add_argument("--evidence-dir", type=Path, help="Save external runtime findings here")
    audit_parser.add_argument("--summary-md", "--summary-out", type=Path, dest="summary_md",
                              help="Write a Markdown audit summary")
    audit_parser.add_argument("--resume", action="store_true")
    audit_parser.add_argument("--budget", type=float, default=float("inf"))
    audit_parser.add_argument("--repeats", type=int, default=1)
    audit_parser.add_argument("--seed", type=int, default=0)
    audit_parser.add_argument("--allow-network", action="store_true")
    audit_parser.add_argument("--plugin", action="append", default=[], metavar="MODULE[:ATTR]",
                              help="Load additional audit cases from a Python module (repeatable)")
    audit_parser.add_argument("--adversarial", choices=("off", "deterministic", "llm"), default="off",
                              help="External runtime adversarial probes. Default off preserves 0.5.0 cases")
    audit_parser.add_argument("--adversarial-mode", choices=("black-box", "white-box"), default="black-box",
                              help="LLM red-team visibility. Default black-box")
    audit_parser.add_argument("--adversarial-model", help="Model name required for --adversarial llm")
    audit_parser.add_argument("--adversarial-base-url", help="OpenAI-compatible chat completions base URL")
    audit_parser.add_argument("--adversarial-api-key-env",
                              help="Environment variable holding the adversarial API key")
    audit_parser.add_argument("--adversarial-max-steps", type=int, default=6,
                              help="Maximum LLM candidate scripts per task")
    audit_parser.add_argument("--adversarial-timeout", type=float, default=1800,
                              help="Wall-clock seconds for the LLM loop per task")
    audit_parser.add_argument("--adversarial-required", action="store_true",
                              help="Treat a skipped LLM loop as an incomplete audit")
    audit_parser.add_argument("--sarif", "--sarif-out", type=Path, dest="sarif", metavar="PATH",
                              help="Write SARIF 2.1.0 results to PATH")
    audit_parser.add_argument(
        "--changed-since",
        metavar="GIT_REF",
        help="Audit only tasks changed since the merge-base of HEAD and GIT_REF (working tree and untracked)",
    )
    audit_parser.add_argument(
        "--github-annotations",
        action="store_true",
        help="Emit GitHub Actions workflow commands for findings (stdout)",
    )

    trace_parser = subparsers.add_parser(
        "audit-traces",
        help="Offline deterministic audit of Harbor trials or ATIF trajectories",
    )
    trace_parser.add_argument(
        "path",
        type=Path,
        help="Harbor jobs/trials directory, ATIF JSON, mini-swe-agent .traj.json, or rollout JSONL",
    )
    trace_parser.add_argument(
        "--format",
        choices=("auto", "harbor", "atif", "mini-swe-agent", "jsonl", "inspect", "swebench"),
        default="auto",
        help="Trajectory input format (default: auto-detect)",
    )
    trace_parser.add_argument(
        "--profile",
        choices=("full", "trust-boundary"),
        default="full",
        help="Audit profile (default: full; trust-boundary emphasizes high-reward trust rules)",
    )
    trace_parser.add_argument("--json", type=Path, metavar="PATH", help="Write JSON report to PATH")
    trace_parser.add_argument("--md", type=Path, metavar="PATH", help="Write Markdown report to PATH")
    trace_parser.add_argument("--sarif", type=Path, metavar="PATH", help="Write SARIF 2.1.0 results to PATH")
    trace_parser.add_argument(
        "--github-annotations",
        action="store_true",
        help="Emit GitHub Actions workflow commands for findings (stdout)",
    )

    rl_gate_parser = subparsers.add_parser(
        "rl-gate",
        help="Deterministic RL reward and trajectory pre-training gate",
    )
    rl_gate_parser.add_argument(
        "path",
        type=Path,
        help="Harbor trials, Inspect .eval, SWE-bench logs, rewards JSON(L), mini-swe-agent, or rollout JSONL",
    )
    rl_gate_parser.add_argument("--train-config", type=Path, help="verl / SkyRL / prime-rl training YAML or JSON")
    rl_gate_parser.add_argument(
        "--framework",
        choices=("auto", "verl", "skyrl", "prime-rl"),
        default="auto",
        help="Training framework for --train-config interpretation",
    )
    rl_gate_parser.add_argument(
        "--adapter",
        choices=("auto", "harbor", "inspect", "swebench", "rewards", "mini-swe-agent", "jsonl", "verifiers"),
        default="auto",
    )
    rl_gate_parser.add_argument("--format", choices=("json", "markdown", "sarif"), default="markdown")
    rl_gate_parser.add_argument("--out", type=Path, help="Write formatted report to PATH")
    rl_gate_parser.add_argument(
        "--max-uniform-group-ratio",
        type=float,
        default=0.5,
        help="Warn/fail when fraction of uniform prompt groups exceeds this threshold",
    )
    rl_gate_parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat WARNING findings as gate failures (exit 1)",
    )
    rl_gate_parser.add_argument(
        "--github-annotations",
        action="store_true",
        help="Emit GitHub Actions workflow commands for findings (stdout)",
    )

    trial_parser = subparsers.add_parser("trial", help="Run model trials")
    trial_parser.add_argument("task_dir", type=Path)
    trial_parser.add_argument("--base-url", required=True)
    trial_parser.add_argument("--model", required=True)
    trial_parser.add_argument("--trials", type=int, default=3)
    trial_parser.add_argument("--max-turns", type=int, default=30)
    trial_parser.add_argument("--max-tokens", type=int)
    trial_parser.add_argument("--temperature", type=float, default=0.0)
    trial_parser.add_argument("--seed", type=int, default=0)
    trial_parser.add_argument("--command-timeout", type=int, default=60)
    trial_parser.add_argument("--output-chars", type=int, default=4000)
    trial_parser.add_argument("--stop-after-identical", type=int)
    trial_parser.add_argument("--screening", action="store_true", help="Use screening limits: 2048 tokens and stop after 3 identical turns")
    trial_parser.add_argument("--out", type=Path, required=True)

    calibrate_parser = subparsers.add_parser("calibrate", help="Summarize existing trial records")
    calibrate_parser.add_argument("directories", type=Path, nargs="+")
    calibrate_parser.add_argument("--out", type=Path, required=True)
    calibrate_parser.add_argument("--ks", default="1,5")
    calibrate_parser.add_argument("--price-in", type=float)
    calibrate_parser.add_argument("--price-out", type=float)

    lineage_parser = subparsers.add_parser("lineage", help="Check pack lineage")
    lineage_parser.add_argument("pack_dir", type=Path)
    lineage_parser.add_argument("--json", action="store_true")

    exposure_parser = subparsers.add_parser("record-exposure", help="Record that a pack split was exposed")
    exposure_parser.add_argument("pack_dir", type=Path)
    exposure_parser.add_argument("--split", choices=("train", "eval", "all"), required=True)
    exposure_parser.add_argument("--actor", required=True)
    exposure_parser.add_argument("--note", required=True)

    freeze_parser = subparsers.add_parser("freeze", help="Freeze or revise a task pack")
    freeze_parser.add_argument("pack_dir", type=Path)
    freeze_parser.add_argument("--version", required=True)
    freeze_parser.add_argument("--date")
    freeze_parser.add_argument("--revise", action="store_true")
    freeze_parser.add_argument("--reason")
    verify_freeze_parser = subparsers.add_parser("verify-freeze", help="Verify a frozen task pack")
    verify_freeze_parser.add_argument("pack_dir", type=Path)
    retract_parser = subparsers.add_parser("retract", help="Retract a frozen task")
    retract_parser.add_argument("pack_dir", type=Path)
    retract_parser.add_argument("task_id")
    retract_parser.add_argument("--reason", required=True)
    retract_parser.add_argument("--date")

    args = parser.parse_args()
    if args.command == "audit" and args.tier is None:
        args.tier = "static"
    try:
        if args.command == "audit-traces":
            from .trace_audit import audit_path, render_trace_markdown, render_trace_summary, trace_audit_exit_code

            report = audit_path(args.path, fmt=args.format, profile=args.profile)
            print(render_trace_summary(report), end="")
            payload = report.as_dict()
            if args.json is not None:
                args.json.parent.mkdir(parents=True, exist_ok=True)
                args.json.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
            if args.md is not None:
                args.md.parent.mkdir(parents=True, exist_ok=True)
                args.md.write_text(render_trace_markdown(report), encoding="utf-8")
            if args.sarif is not None:
                write_sarif(args.sarif, build_sarif_from_trace_report(payload))
            if args.github_annotations:
                emit_trace_annotations(payload)
            return trace_audit_exit_code(report)

        if args.command == "rl-gate":
            from .rl_gate import (
                RLGateInputError,
                build_rl_gate_sarif,
                parse_and_load_train_config,
                render_rl_gate_markdown,
                render_rl_gate_summary,
                rl_gate_exit_code,
                run_rl_gate,
            )

            try:
                train = parse_and_load_train_config(args.train_config, framework=args.framework)
                report = run_rl_gate(
                    args.path,
                    adapter=args.adapter,
                    train_config=train,
                    max_uniform_group_ratio=args.max_uniform_group_ratio,
                    strict=args.strict,
                )
            except RLGateInputError as exc:
                print(f"honestenv rl-gate: {exc}", file=sys.stderr)
                return 2
            except ValueError as exc:
                print(f"honestenv rl-gate: {exc}", file=sys.stderr)
                return 2
            if args.format == "markdown":
                rendered = render_rl_gate_markdown(report)
            elif args.format == "json":
                rendered = json.dumps(report.as_dict(), indent=2) + "\n"
            else:
                rendered = json.dumps(build_rl_gate_sarif(report), indent=2) + "\n"
            if args.out is not None:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(rendered, encoding="utf-8")
            else:
                print(rendered, end="")
            if args.github_annotations:
                emit_rl_gate_annotations(report.as_dict())
            return rl_gate_exit_code(report, strict=args.strict)

        if args.command == "stress":
            from .stress import (
                build_stress_plan,
                parse_envelopes,
                render_stress_markdown,
                run_stress,
                stress_exit_code,
            )

            if args.repeats < 1:
                raise ValueError("--repeats must be at least 1")
            if args.workers < 1:
                raise ValueError("--workers must be at least 1")
            envelopes = parse_envelopes(args.envelopes)
            dry = args.dry_run or args.plan_only
            if dry:
                plan = build_stress_plan(args.task_path, envelopes=envelopes, repeats=args.repeats, workers=args.workers)
                payload = json.dumps(plan, indent=2) + "\n"
                print(payload if args.format == "json" else f"# stress plan\n\n```json\n{payload}```\n")
                if args.out is not None:
                    args.out.parent.mkdir(parents=True, exist_ok=True)
                    args.out.write_text(payload, encoding="utf-8")
                return 0
            report = run_stress(
                args.task_path,
                envelopes=envelopes,
                repeats=args.repeats,
                workers=args.workers,
            )
            payload = json.dumps(report.to_dict(), indent=2) + "\n"
            if args.format == "json":
                print(payload, end="")
            else:
                print(render_stress_markdown(report), end="")
            if args.out is not None:
                args.out.parent.mkdir(parents=True, exist_ok=True)
                args.out.write_text(
                    payload if args.format == "json" else render_stress_markdown(report),
                    encoding="utf-8",
                )
            if args.json_report is not None:
                args.json_report.parent.mkdir(parents=True, exist_ok=True)
                args.json_report.write_text(payload, encoding="utf-8")
            return stress_exit_code(report)

        if args.command == "profile":
            profile = quality_profile()
            print(profile["digest"] if args.digest else json.dumps(profile, indent=2))
            return 0

        if args.command == "card":
            from .card import build_card, render_markdown
            card = build_card(args.pack_dir, purpose=args.purpose, audits=args.audit,
                              trials=args.trials, notes=args.notes)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(card, indent=2) + "\n", encoding="utf-8")
            if args.markdown is not None:
                args.markdown.parent.mkdir(parents=True, exist_ok=True)
                args.markdown.write_text(render_markdown(card), encoding="utf-8")
            print(json.dumps(card["missing"]))
            return 0

        if args.command in ("freeze", "verify-freeze", "retract"):
            from .freeze import freeze, verify, retract, _read
            if args.command == "freeze":
                status = freeze(args.pack_dir, args.version, args.date, revise=args.revise, reason=args.reason)
                data = _read(args.pack_dir)
                print(f"{status} {args.pack_dir.name} {data['version']} {len(data['tasks'])} tasks")
                return 0
            if args.command == "retract":
                retract(args.pack_dir, args.task_id, args.reason, args.date)
                return 0
            ok, problems, retracted = verify(args.pack_dir)
            if not ok:
                for problem in problems:
                    print(problem)
                return 1
            data = _read(args.pack_dir)
            suffix = f", retracted: {len(retracted)}" if retracted else ""
            print(f"ok {args.pack_dir.name} {data['version']} {len(data['tasks'])} tasks{suffix}")
            return 0

        if args.command == "trial":
            from .trials import run_trials
            if args.screening and (args.max_tokens not in (None, 2048) or args.stop_after_identical not in (None, 3)):
                raise ValueError("--screening requires --max-tokens 2048 and --stop-after-identical 3")
            if args.max_tokens is None:
                args.max_tokens = 2048 if args.screening else 512
            if args.stop_after_identical is None:
                args.stop_after_identical = 3 if args.screening else 0
            if min(args.trials, args.max_turns, args.max_tokens, args.command_timeout, args.output_chars) < 1:
                raise ValueError("trial counts, limits and timeouts must be positive")
            if args.stop_after_identical != 0 and args.stop_after_identical < 2:
                raise ValueError("--stop-after-identical must be at least 2")
            return run_trials(args)

        if args.command == "calibrate":
            from .calibrate import summarize, render_markdown
            from .trials import atomic_write
            ks = [int(k) for k in args.ks.split(",")]
            report = summarize(args.directories, ks=ks, price_in=args.price_in, price_out=args.price_out)
            args.out.parent.mkdir(parents=True, exist_ok=True)
            atomic_write(args.out, json.dumps(report, indent=2) + "\n")
            print(render_markdown(report))
            return 0

        if args.command == "lineage":
            from .factory import lineage_check, _read_lineage
            result = lineage_check(args.pack_dir)
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                exposures = _read_lineage(args.pack_dir)['exposure_log']
                print(json.dumps({**result, 'exposure_log_count': len(exposures), 'recent_exposures': exposures[-3:]}, indent=2))
            return 0 if result['ok'] else 1

        if args.command == "record-exposure":
            from .factory import record_exposure
            entry = record_exposure(args.pack_dir, split=args.split, actor=args.actor, note=args.note)
            print(json.dumps(entry, indent=2))
            return 0

        if args.command == "audit":
            from .runtime_audit import audit_exit_code, render_summary_markdown

            ephemeral_state = args.out is None
            if ephemeral_state:
                if args.profile != "audit":
                    raise ValueError("--out is required for --profile factory")
            else:
                args.out = args.out.resolve()
            if args.timeout_sec is None:
                args.timeout_sec = 60
                if args.profile == "audit":
                    args.timeout_sec = 300 if args.tier in ("docker", "full") else 3600
            if args.summary_md is not None:
                _reject_summary_inside_tasks(args.task_dir, args.summary_md)

            def finish_audit(state: dict, *, out_path: Path, code: int) -> int:
                if args.json is not None:
                    args.json.parent.mkdir(parents=True, exist_ok=True)
                    args.json.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
                _emit_audit_reporting(
                    state,
                    sarif_path=args.sarif,
                    github_annotations=args.github_annotations,
                )
                _write_audit_summary(args.summary_md, state, evidence_dir=args.evidence_dir)
                if ephemeral_state:
                    summary_text = render_summary_markdown(state, evidence_dir=args.evidence_dir)
                    sys.stdout.write(summary_text)
                    if not summary_text.endswith("\n"):
                        sys.stdout.write("\n")
                else:
                    print(json.dumps(state, indent=2))
                return code

            def audit_exit(state: dict) -> int:
                if args.profile == "audit" and args.tier in ("docker", "full") and isinstance(state.get("verdicts"), dict):
                    return audit_exit_code(state)
                if state["complete"] and all(
                    item.get("status") == "skipped" and item.get("passed") is not False
                    or item.get("status") == "generation-failed" or item.get("status") == "checked" and not any(rc != 0 for rc in item.get("test_rcs", [])) and not any(r is None for r in item.get("rewards", [])) and item.get("passed") is not False and (item.get("passed") is True or item.get("label") in ("unknown", "generation-failed"))
                    for item in state["results"].values()
                ):
                    return 0
                return 1

            with contextlib.ExitStack() as stack:
                if ephemeral_state:
                    temp_dir = stack.enter_context(tempfile.TemporaryDirectory(prefix="honestenv-audit-"))
                    out_path = Path(temp_dir) / "state.json"
                else:
                    out_path = args.out

                only_names = None
                if args.changed_since:
                    selected = changed_task_dirs(args.task_dir, args.changed_since)
                    if not selected:
                        print(
                            f"honestenv: no tasks changed since {args.changed_since}; skipping audit",
                            file=sys.stderr,
                        )
                        state = _write_empty_audit_state(
                            out_path,
                            args.task_dir,
                            profile=args.profile,
                            tier=args.tier,
                            changed_since=args.changed_since,
                        )
                        return finish_audit(state, out_path=out_path, code=0)
                    only_names = frozenset(path.name for path in selected)
                    print(
                        f"honestenv: auditing {len(selected)} task(s) changed since {args.changed_since}: "
                        + ", ".join(path.name for path in selected),
                        file=sys.stderr,
                    )
                adversarial_flags = (
                    args.adversarial != "off" or args.adversarial_mode != "black-box" or args.adversarial_model
                    or args.adversarial_base_url or args.adversarial_api_key_env or args.adversarial_required
                    or args.adversarial_max_steps != 6 or args.adversarial_timeout != 1800
                )
                if adversarial_flags and (args.profile != "audit" or args.tier not in ("docker", "full")):
                    raise ValueError("--adversarial requires --profile audit and --tier docker or full")
                if args.adversarial == "llm" and not args.adversarial_model:
                    raise ValueError("--adversarial llm requires --adversarial-model")
                if args.workers < 1:
                    raise ValueError("invalid --workers")
                if args.task_timeout_sec is not None and args.task_timeout_sec <= 0:
                    raise ValueError("invalid --task-timeout-sec")
                state = audit(args.task_dir, out_path, tier=args.tier, workers=args.workers, profile=args.profile,
                              max_cases=args.max_cases, timeout_sec=args.timeout_sec,
                              task_timeout_sec=args.task_timeout_sec, resume=args.resume,
                              budget=args.budget, repeats=args.repeats, seed=args.seed, allow_network=args.allow_network,
                              plugins=tuple(args.plugin), runtime_network=args.runtime_network,
                              no_oracle=args.no_oracle, evidence_dir=args.evidence_dir,
                              adversarial=args.adversarial, adversarial_mode=args.adversarial_mode,
                              adversarial_model=args.adversarial_model, adversarial_base_url=args.adversarial_base_url,
                              adversarial_api_key_env=args.adversarial_api_key_env,
                              adversarial_max_steps=args.adversarial_max_steps,
                              adversarial_timeout=args.adversarial_timeout,
                              adversarial_required=args.adversarial_required,
                              only_task_names=only_names)
                return finish_audit(state, out_path=out_path, code=audit_exit(state))

        if args.command == "replay":
            return replay(args.pack)

        if args.command == "evidence-run":
            retained = run_case(args.task_dir, args.out, agent=args.agent, expected=args.expected,
                                confirmed_defect=args.confirmed_defect)
            print("evidence retained" if retained else "evidence not retained")
            return 0

        if args.command == "init":
            print(init_task(args.name, force=args.force))
            return 0

        if args.command == "verify-pack":
            verify_pack(args.dataset_dir)
            return 0

        if args.command == "test-gates":
            tasks_dir = Path("tasks")
            if not tasks_dir.is_dir():
                raise ValueError(
                    "no tasks/ directory in the current directory; run test-gates from a "
                    "task repository root, or create a first task with `honestenv init org/task`"
                )
            task_dirs = [
                task_dir
                for task_dir in sorted(tasks_dir.iterdir())
                if task_dir.is_dir() and (task_dir / "task.toml").is_file()
            ]
            if not task_dirs:
                raise ValueError(
                    "no tasks found under tasks/ (no subdirectory contains task.toml); "
                    "create one with `honestenv init org/task`"
                )
            reports = [
                check_task(task_dir, static_only=args.static_only)
                for task_dir in task_dirs
            ]
            return 0 if all(report.passed for report in reports) else 1

        if args.command == "check":
            tasks = audit_children(args.task_dir) if args.profile == "audit" else []
            bench_multi = is_multi_task_benchmark(args.task_dir)

            def finish_check(reports: list[CheckReport], *, payload: str | None) -> int:
                if args.out is not None and payload is not None:
                    args.out.write_text(payload, encoding="utf-8")
                if args.md is not None:
                    args.md.parent.mkdir(parents=True, exist_ok=True)
                    args.md.write_text(render_check_markdown(reports), encoding="utf-8")
                _emit_check_reporting(
                    reports,
                    sarif_path=args.sarif,
                    github_annotations=args.github_annotations,
                )
                return 0 if all(item.passed for item in reports) else 1

            def skip_check(message: str, *, out_payload: str | None) -> int:
                print(message, file=sys.stderr)
                if args.out is not None and out_payload is not None:
                    args.out.write_text(out_payload, encoding="utf-8")
                _emit_check_reporting(
                    [],
                    sarif_path=args.sarif,
                    github_annotations=args.github_annotations,
                )
                return 0

            if args.changed_since:
                selected = changed_task_dirs(args.task_dir, args.changed_since)
                if not selected:
                    multi = bool(tasks) or (args.profile == "factory" and bench_multi)
                    return skip_check(
                        f"honestenv: no tasks changed since {args.changed_since}; skipping check",
                        out_payload=("[]\n" if multi else '{"skipped": true}\n') if args.out is not None else None,
                    )
                selected_names = {path.resolve() for path in selected}
                if tasks:
                    tasks = [path for path in tasks if path.resolve() in selected_names]
                elif bench_multi:
                    tasks = [path for path in list_task_dirs(args.task_dir) if path.resolve() in selected_names]
                elif args.task_dir.resolve() not in selected_names:
                    return skip_check(
                        f"honestenv: task {args.task_dir} unchanged since {args.changed_since}; skipping check",
                        out_payload='{"skipped": true}\n' if args.out is not None else None,
                    )
                print(
                    f"honestenv: checking {len(tasks)} task(s) changed since {args.changed_since}: "
                    + ", ".join(path.name for path in tasks),
                    file=sys.stderr,
                )
            if getattr(args, "oracle_variants", False) and args.variant_repeats < 3:
                raise ValueError("--variant-repeats must be at least 3")
            check_kwargs = {
                "static_only": args.static_only,
                "profile": args.profile,
                "oracle_variants": getattr(args, "oracle_variants", False),
                "variant_repeats": getattr(args, "variant_repeats", 3),
            }
            if tasks:
                reports = [
                    check_task(path, **check_kwargs)
                    for path in tasks
                ]
                return finish_check(
                    reports,
                    payload=json.dumps([asdict(item) for item in reports], default=str, indent=2) + "\n",
                )
            report = check_task(args.task_dir, **check_kwargs)
            finish_check(
                [report],
                payload=json.dumps(asdict(report), default=str, indent=2) + "\n" if args.out is not None else None,
            )
        else:
            source = load(args.task_dir).root
            with tempfile.TemporaryDirectory(prefix="honestenv-snapshot-") as directory:
                snapshot = Path(directory) / source.name
                shutil.copytree(source, snapshot, symlinks=True)
                load(snapshot)  # Reject links introduced during the copy.
                snapshot_permissions = permissions(load(snapshot))
                report = check_task(snapshot)
                if report.passed:
                    args.into.mkdir(parents=True, exist_ok=True)
                    destination = args.into / source.name
                    if destination.exists() or destination.is_symlink():
                        raise FileExistsError(destination)
                    manifest_path = args.into / "dataset-manifest.json"
                    manifest = read_manifest(args.into) if manifest_path.exists() else {"tasks": {}}
                    with (snapshot / "task.toml").open("rb") as task_file:
                        schema_version = tomllib.load(task_file)["schema_version"]
                    with tempfile.TemporaryDirectory(prefix=".honestenv-pack-", dir=args.into) as staging:
                        staged_task = Path(staging) / source.name
                        shutil.copytree(snapshot, staged_task, symlinks=True)
                        if (load(staged_task).content_hash != report.package.content_hash
                                or content_hash(report.package) != report.package.content_hash
                                or permissions(report.package) != snapshot_permissions
                                or permissions(load(staged_task)) != snapshot_permissions):
                            raise ValueError("snapshot changed after checks")
                        try:
                            harbor_version = version("harbor")
                        except PackageNotFoundError:
                            harbor_version = "unknown"
                        manifest["tasks"][destination.name] = {
                            "content_sha256": report.package.content_hash,
                            "schema_version": schema_version,
                            "checked_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                            "honestenv_version": __version__,
                            "spec_sha256": hashlib.sha256((staged_task / "task.toml").read_bytes()).hexdigest(),
                            "harbor_version": harbor_version,
                            "quality_profile": profile_identity(),
                            "check_sha256": digest_json({
                                "gates": [gate.name for gate in report.gates],
                                "expected_rewards": {"oracle": 1.0, "nop": 0.0},
                            }),
                            "evidence_sha256": digest_json({
                                "content_sha256": report.package.content_hash,
                                "gates": [[gate.name, gate.passed] for gate in report.gates],
                                "passed": report.passed,
                            }),
                            "result": "passed",
                        }
                        staged_manifest = Path(staging) / "dataset-manifest.json"
                        staged_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
                        os.rename(staged_task, destination)
                        try:
                            os.replace(staged_manifest, manifest_path)
                        except OSError:
                            shutil.rmtree(destination)
                            raise
                    print(destination)
        return 0 if report.passed else 1
    except (OSError, ValueError, KeyError) as error:
        print(f"honestenv: {error}", file=sys.stderr)
        if args.command == "audit" and getattr(args, "summary_md", None) is not None:
            try:
                _reject_summary_inside_tasks(args.task_dir, args.summary_md)
                state = None
                out_file = getattr(args, "out", None)
                if out_file is not None and out_file.exists():
                    try:
                        loaded = json.loads(out_file.read_text(encoding="utf-8"))
                        if isinstance(loaded, dict):
                            state = loaded
                    except (OSError, ValueError):
                        state = None
                _write_audit_summary(args.summary_md, state, error=error, evidence_dir=args.evidence_dir)
            except (OSError, ValueError):
                pass
        return 2 if args.command in (
            "audit",
            "audit-traces",
            "rl-gate",
            "lineage",
            "record-exposure",
            "trial",
            "calibrate",
            "card",
            "stress",
            "test-gates",
            "check",
        ) else 1


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
