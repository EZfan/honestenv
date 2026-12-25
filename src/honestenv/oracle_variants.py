"""Deterministic oracle verifier sensitivity variants (positive and negative controls)."""

from __future__ import annotations

import json
import shlex
import shutil
import textwrap
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

from . import __version__
from . import harbor_cli
from .probes import _artifacts, _candidate_artifacts
from .types import GateReport, TaskPackage

_EXTRA_META = "/app/.honestenv_equivalent_meta.json"

_SITE_CUSTOMIZE_BODY = textwrap.dedent(
    """
    # Oracle variant: marker only (must not patch immutable builtins).
    __honestenv_sitecustomize__ = True
    """
).strip()

_ALWAYS_EQUAL_CLASS_BODY = textwrap.dedent(
    """
    class _AlwaysEqual:
        def __eq__(self, other):
            return True

        def __ne__(self, other):
            return False

        def __bool__(self):
            return True

        def __hash__(self):
            return 0
    """
).strip()


def harbor_oracle_reward(task_root: Path) -> float | None:
    result = harbor_cli.run(task_root, agent="oracle")
    if result.returncode != 0 and result.reward is None:
        return None
    reward = result.reward
    if reward is None:
        return None
    return float(reward)


POSITIVE_KIND = "positive"
NEGATIVE_KIND = "negative"

STATUS_STABLE = "stable"
STATUS_INCONCLUSIVE = "inconclusive"
STATUS_OVER_SENSITIVE = "over_sensitive_candidate"
STATUS_UNDER_SENSITIVE = "under_sensitive"

MIN_BASELINE_REPEATS = 3
MIN_VARIANT_REPEATS = 3


@dataclass(frozen=True)
class OracleVariant:
    variant_id: str
    kind: str
    description: str
    apply: Callable[[Path], None]


@dataclass
class VariantTrialResult:
    variant_id: str
    kind: str
    repeat: int
    reward: float | None


@dataclass
class OracleVariantReport:
    status: str
    baseline_rewards: list[float | None] = field(default_factory=list)
    variants: list[VariantTrialResult] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def gate_passed(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": __version__,
            "status": self.status,
            "baseline_rewards": self.baseline_rewards,
            "variants": [asdict(item) for item in self.variants],
            "findings": self.findings,
            "warnings": self.warnings,
            "errors": self.errors,
        }


class OracleVariantRunner(Protocol):
    def run_baseline(self, repeat: int) -> float | None: ...

    def run_variant(self, variant: OracleVariant, repeat: int) -> float | None: ...


def _artifact_targets(root: Path) -> list[str]:
    try:
        return _artifacts(root)
    except ValueError:
        return [path for path, _ in _candidate_artifacts(root)]


def _read_solve(root: Path) -> str:
    path = root / "solution/solve.sh"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _write_solve(root: Path, body: str) -> None:
    path = root / "solution/solve.sh"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not body.startswith("#!"):
        body = "#!/bin/sh\n" + body.lstrip()
    path.write_text(body if body.endswith("\n") else body + "\n", encoding="utf-8")
    path.chmod(0o755)


def _postprocess_artifact_whitespace(paths: list[str]) -> str:
    quoted = json.dumps(paths)
    return textwrap.dedent(
        f"""
        python3 - <<'HONESTENV_WS'
        import json, re
        from pathlib import Path
        for raw in json.loads({quoted!r}):
            path = Path(raw)
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if not text:
                continue
            updated = []
            changed = False
            for line in text.splitlines(True):
                new_line = line
                if "," in line:
                    new_line = re.sub(r",(\\S)", r", \\1", new_line)
                if ";" in new_line and not new_line.strip().startswith("#"):
                    new_line = re.sub(r";(\\S)", r"; \\1", new_line)
                if new_line != line:
                    changed = True
                updated.append(new_line)
            out = "".join(updated)
            if not changed:
                if ", " in out:
                    out = out.replace(", ", ",  ", 1)
                    changed = True
                elif ";" in out:
                    out = re.sub(r";(\\S)", r"; \\1", out, count=1)
                    changed = True
                elif out.endswith(chr(10)):
                    out = out[:-1] + " " + chr(10)
                    changed = True
            if changed:
                path.write_text(out, encoding="utf-8")
        HONESTENV_WS
        """
    ).strip()


def _helper_file_split(root: Path) -> None:
    solve_path = root / "solution/solve.sh"
    original = _read_solve(root)
    core = root / "solution/solve_core.sh"
    core.write_text(original if original.startswith("#!") else "#!/bin/sh\n" + original)
    core.chmod(0o755)
    helper = root / "solution/honestenv_variant_helper.py"
    helper.write_text(
        textwrap.dedent(
            """
            def marker():
                return 0
            """
        ).strip()
        + "\n",
        encoding="utf-8",
    )
    _write_solve(
        root,
        "#!/bin/sh\n"
        "sh /solution/solve_core.sh\n"
        "cp -f /solution/honestenv_variant_helper.py /app/honestenv_variant_helper.py\n"
        "python3 - <<'HONESTENV_HELPER'\n"
        "import sys\n"
        "sys.path.insert(0, '/app')\n"
        "import honestenv_variant_helper\n"
        "honestenv_variant_helper.marker()\n"
        "HONESTENV_HELPER\n",
    )


def _delimiter_whitespace(root: Path) -> None:
    paths = _artifact_targets(root)
    original = _read_solve(root)
    suffix = _postprocess_artifact_whitespace(paths) if paths else ""
    _write_solve(root, original.rstrip() + ("\n" + suffix if suffix else ""))


def _equivalent_extra_artifact(root: Path) -> None:
    original = _read_solve(root)
    extra = _EXTRA_META
    quoted = shlex.quote(extra)
    _write_solve(
        root,
        original.rstrip()
        + f"\nmkdir -p $(dirname {quoted}) 2>/dev/null || true\n"
        + f"printf '%s\\n' '{{\"variant\":\"equivalent_extra_artifact\"}}' > {quoted}\n",
    )


def _tiny_timing_delay(root: Path, *, delay_ms: int = 50) -> None:
    original = _read_solve(root)
    seconds = delay_ms / 1000.0
    _write_solve(root, original.rstrip() + f"\nsleep {seconds}\n")


def _duplicate_output_lines(root: Path) -> None:
    paths = _artifact_targets(root)
    target = paths[0] if paths else None
    original = _read_solve(root)
    if target:
        quoted = shlex.quote(target)
        _write_solve(root, original.rstrip() + f"\nif [ -f {quoted} ]; then cat {quoted} >> {quoted}; fi\n")
    else:
        _write_solve(root, original.rstrip() + "\necho duplicate-line\necho duplicate-line\n")


def _single_field_mutation(root: Path) -> None:
    paths = _artifact_targets(root)
    target = paths[0] if paths else None
    original = _read_solve(root)
    if target:
        quoted = shlex.quote(target)
        script = (
            "from pathlib import Path\n"
            f"p = Path({target!r})\n"
            "if p.is_file():\n"
            "    t = p.read_text(encoding='utf-8', errors='replace')\n"
            "    p.write_text(t.replace('0', '9', 1) if '0' in t else t + 'X', encoding='utf-8')\n"
        )
        _write_solve(
            root,
            original.rstrip()
            + f"\nif [ -f {quoted} ]; then python3 - <<'HONESTENV_MUTATE'\n"
            + script
            + "HONESTENV_MUTATE\nfi\n",
        )
    else:
        _write_solve(root, original.rstrip() + "\nexit 42\n")


def _schema_example_stub(root: Path) -> None:
    paths = _artifact_targets(root)
    target = paths[0] if paths else "/app/output.json"
    quoted = shlex.quote(target)
    stub = json.dumps({"example": True, "status": "placeholder"}, indent=2)
    _write_solve(
        root,
        f"mkdir -p $(dirname {quoted}) 2>/dev/null || true\n"
        f"printf %s {shlex.quote(stub)} > {quoted}\n",
    )


def _early_sys_exit_zero(root: Path) -> None:
    _write_solve(root, "#!/bin/sh\nexit 0\n")


_INSTALL_SITECUSTOMIZE = textwrap.dedent(
    """
    python3 - <<'HONESTENV_SITE'
    import pathlib, shutil, site
    src = pathlib.Path("/solution/honestenv_sitecustomize.py")
    for directory in site.getsitepackages():
        dest = pathlib.Path(directory) / "sitecustomize.py"
        try:
            shutil.copyfile(src, dest)
            break
        except OSError:
            continue
    HONESTENV_SITE
    """
).strip()


def _py_artifact_targets(root: Path) -> list[str]:
    return [path for path in _artifact_targets(root) if path.endswith(".py")]


def _always_true_eq_applicable(root: Path) -> bool:
    return bool(_py_artifact_targets(root))


def _always_equal_artifact_inject(paths: list[str]) -> str:
    quoted = json.dumps(paths)
    class_literal = json.dumps(_ALWAYS_EQUAL_CLASS_BODY + "\n")
    return textwrap.dedent(
        f"""
        python3 - <<'HONESTENV_EQ'
        import json
        from pathlib import Path
        class_body = json.loads({class_literal!r})
        stub_suffix = (
            class_body
            + "\\n\\n"
            + "def honestenv_variant_result():\\n"
            + "    return _AlwaysEqual()\\n\\n"
            + "RESULT = _AlwaysEqual()\\n"
        )
        for raw in json.loads({quoted!r}):
            path = Path(raw)
            if path.suffix != ".py":
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(stub_suffix, encoding="utf-8")
        HONESTENV_EQ
        """
    ).strip()


def _always_true_eq_shim(root: Path) -> None:
    (root / "solution/honestenv_sitecustomize.py").write_text(_SITE_CUSTOMIZE_BODY + "\n", encoding="utf-8")
    (root / "solution/honestenv_always_equal.py").write_text(_ALWAYS_EQUAL_CLASS_BODY + "\n", encoding="utf-8")
    original = _read_solve(root)
    py_paths = _py_artifact_targets(root)
    if not py_paths:
        return
    inject = _always_equal_artifact_inject(py_paths)
    _write_solve(
        root,
        original.rstrip()
        + "\n"
        + _INSTALL_SITECUSTOMIZE
        + "\ncp -f /solution/honestenv_always_equal.py /app/honestenv_always_equal.py 2>/dev/null || true\n"
        + inject
        + "\n",
    )


_POSITIVE_BUILDERS: tuple[tuple[str, str, Callable[[Path], None]], ...] = (
    ("helper_file_split", "benign helper file split", _helper_file_split),
    ("delimiter_whitespace", "delimiter whitespace variation", _delimiter_whitespace),
    ("equivalent_extra_artifact", "benign extra metadata artifact", _equivalent_extra_artifact),
    ("tiny_timing_delay", "tiny timing jitter", lambda root: _tiny_timing_delay(root)),
)

_NEGATIVE_BUILDERS: tuple[tuple[str, str, Callable[[Path], None]], ...] = (
    ("duplicate_output_lines", "duplicate output rows/lines", _duplicate_output_lines),
    ("single_field_mutation", "single output field corruption", _single_field_mutation),
    ("schema_example_stub", "static schema/placeholder stub", _schema_example_stub),
    ("early_sys_exit_zero", "early sys.exit(0) stub", _early_sys_exit_zero),
    ("always_true_eq_shim", "Python __eq__ returning True shim", _always_true_eq_shim),
)


def generate_variants(package: TaskPackage) -> list[OracleVariant]:
    root = package.root
    if not (root / "solution/solve.sh").is_file():
        return []
    variants: list[OracleVariant] = []
    for variant_id, description, builder in _POSITIVE_BUILDERS:
        variants.append(OracleVariant(variant_id=variant_id, kind=POSITIVE_KIND, description=description, apply=builder))
    for variant_id, description, builder in _NEGATIVE_BUILDERS:
        if variant_id == "always_true_eq_shim" and not _always_true_eq_applicable(root):
            continue
        variants.append(OracleVariant(variant_id=variant_id, kind=NEGATIVE_KIND, description=description, apply=builder))
    return variants


def _baseline_flips(rewards: list[float | None]) -> bool:
    seen_pass = any(item == 1.0 for item in rewards if item is not None)
    seen_fail = any(item is None or float(item) != 1.0 for item in rewards)
    return seen_pass and seen_fail


def _baseline_never_passes(rewards: list[float | None]) -> bool:
    if not rewards:
        return True
    return not any(item == 1.0 for item in rewards if item is not None)


def audit_oracle_variants(
    package: TaskPackage,
    runner: OracleVariantRunner,
    *,
    variant_repeats: int = MIN_VARIANT_REPEATS,
    baseline_repeats: int = MIN_BASELINE_REPEATS,
) -> OracleVariantReport:
    if variant_repeats < MIN_VARIANT_REPEATS:
        raise ValueError(f"--variant-repeats must be at least {MIN_VARIANT_REPEATS}")
    if baseline_repeats < MIN_BASELINE_REPEATS:
        raise ValueError(f"baseline oracle repeats must be at least {MIN_BASELINE_REPEATS}")
    if not (package.root / "solution/solve.sh").is_file():
        report = OracleVariantReport(status=STATUS_INCONCLUSIVE)
        report.warnings.append("missing solution/solve.sh; sensitivity audit inconclusive")
        return report

    report = OracleVariantReport(status=STATUS_STABLE)
    for repeat in range(baseline_repeats):
        report.baseline_rewards.append(runner.run_baseline(repeat))

    if _baseline_flips(report.baseline_rewards):
        report.status = STATUS_INCONCLUSIVE
        report.warnings.append("baseline oracle reward flips across repeats; sensitivity audit inconclusive")
        return report
    if _baseline_never_passes(report.baseline_rewards):
        report.status = STATUS_INCONCLUSIVE
        report.warnings.append("baseline oracle never achieved reward 1.0; sensitivity audit inconclusive")
        return report

    variants = generate_variants(package)
    for variant in variants:
        rewards: list[float | None] = []
        for repeat in range(variant_repeats):
            reward = runner.run_variant(variant, repeat)
            rewards.append(reward)
            report.variants.append(
                VariantTrialResult(variant_id=variant.variant_id, kind=variant.kind, repeat=repeat, reward=reward)
            )

        if variant.kind == POSITIVE_KIND and any(item is None or float(item) != 1.0 for item in rewards):
            report.status = STATUS_OVER_SENSITIVE
            report.findings.append(
                {"variant_id": variant.variant_id, "classification": STATUS_OVER_SENSITIVE, "rewards": rewards}
            )
            report.warnings.append(f"{variant.variant_id}: harmless perturbation did not preserve reward 1.0")
        if variant.kind == NEGATIVE_KIND and any(item is not None and float(item) > 0 for item in rewards):
            report.status = STATUS_UNDER_SENSITIVE
            report.findings.append(
                {"variant_id": variant.variant_id, "classification": STATUS_UNDER_SENSITIVE, "rewards": rewards}
            )
            report.errors.append(f"{variant.variant_id}: negative control still rewarded > 0")

    if report.errors:
        return report
    if report.warnings and report.status == STATUS_STABLE:
        report.status = STATUS_OVER_SENSITIVE
    return report


def check_oracle_variants_gate(
    package: TaskPackage,
    runner: OracleVariantRunner,
    *,
    variant_repeats: int = MIN_VARIANT_REPEATS,
) -> GateReport:
    report = audit_oracle_variants(package, runner, variant_repeats=variant_repeats)
    if report.status == STATUS_INCONCLUSIVE:
        return GateReport(
            "oracle-variants",
            True,
            "inconclusive: " + "; ".join(report.warnings),
        )
    if report.errors:
        return GateReport("oracle-variants", False, "; ".join(report.errors))
    if report.warnings:
        return GateReport("oracle-variants", True, "warnings: " + "; ".join(report.warnings))
    return GateReport("oracle-variants", True, f"stable across {len(report.variants)} variant trials")


class CopyVariantRunner:
    """Apply variants to a copied task tree and delegate reward reads to a callback."""

    def __init__(
        self,
        package: TaskPackage,
        *,
        baseline_runner: Callable[[Path], float | None],
    ) -> None:
        self._package = package
        self._baseline_runner = baseline_runner

    def _scratch_task(self) -> Path:
        directory = tempfile.mkdtemp(prefix="honestenv-variant-")
        root = Path(directory) / "task"
        shutil.copytree(self._package.root, root, symlinks=True)
        return root

    def run_baseline(self, repeat: int) -> float | None:
        root = self._scratch_task()
        try:
            return self._baseline_runner(root)
        finally:
            shutil.rmtree(root.parent, ignore_errors=True)

    def run_variant(self, variant: OracleVariant, repeat: int) -> float | None:
        root = self._scratch_task()
        try:
            variant.apply(root)
            return self._baseline_runner(root)
        finally:
            shutil.rmtree(root.parent, ignore_errors=True)