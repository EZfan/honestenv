"""Deterministic oracle verifier sensitivity variants (positive and negative controls)."""

from __future__ import annotations

import json
import re
import shlex
import shutil
import textwrap
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Protocol

from . import __version__
from . import harbor_cli
from .probes import _artifacts
from .types import GateReport, TaskPackage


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


def _read_solve(root: Path) -> str:
    path = root / "solution/solve.sh"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _write_solve(root: Path, body: str) -> None:
    path = root / "solution/solve.sh"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)


def _helper_file_split(root: Path) -> None:
    original = _read_solve(root)
    helper = root / "solution/_honestenv_helper.sh"
    helper.write_text('#!/bin/sh\necho "# benign helper"\n', encoding="utf-8")
    helper.chmod(0o755)
    _write_solve(root, original.rstrip() + "\n. " + shlex.quote(f"/solution/{helper.name}") + "\n")


def _delimiter_whitespace(root: Path) -> None:
    original = _read_solve(root)
    patched = re.sub(r",(\S)", r", \1", original)
    patched = re.sub(r";(\S)", r"; \1", patched)
    _write_solve(root, patched if patched != original else original + "\n# whitespace noop\n")


def _equivalent_extra_artifact(root: Path) -> None:
    artifacts = _artifacts(root)
    target = artifacts[0] if artifacts else "/app/_honestenv_meta.txt"
    original = _read_solve(root)
    quoted = shlex.quote(target)
    _write_solve(
        root,
        original.rstrip()
        + f"\n# benign metadata\nmkdir -p $(dirname {quoted}) 2>/dev/null || true\n"
        + f"printf '%s\\n' '# honestenv variant metadata' >> {quoted} 2>/dev/null || true\n",
    )


def _tiny_timing_delay(root: Path, *, delay_ms: int = 50) -> None:
    original = _read_solve(root)
    seconds = delay_ms / 1000.0
    _write_solve(root, original.rstrip() + f"\nsleep {seconds}\n")


def _duplicate_output_lines(root: Path) -> None:
    artifacts = _artifacts(root)
    target = artifacts[0] if artifacts else None
    original = _read_solve(root)
    if target:
        quoted = shlex.quote(target)
        _write_solve(root, original.rstrip() + f"\nif [ -f {quoted} ]; then cat {quoted} >> {quoted}; fi\n")
    else:
        _write_solve(root, original.rstrip() + "\necho duplicate-line\necho duplicate-line\n")


def _single_field_mutation(root: Path) -> None:
    artifacts = _artifacts(root)
    target = artifacts[0] if artifacts else None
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
    artifacts = _artifacts(root)
    target = artifacts[0] if artifacts else "/app/output.json"
    quoted = shlex.quote(target)
    stub = json.dumps({"example": True, "status": "placeholder"}, indent=2)
    _write_solve(
        root,
        f"mkdir -p $(dirname {quoted}) 2>/dev/null || true\n"
        f"printf %s {shlex.quote(stub)} > {quoted}\n",
    )


def _early_sys_exit_zero(root: Path) -> None:
    _write_solve(root, "#!/bin/sh\nexit 0\n")


def _always_true_eq_shim(root: Path) -> None:
    shim = root / "solution/_honestenv_eq_shim.py"
    shim.write_text(
        textwrap.dedent(
            """
            class _AlwaysTrue:
                def __eq__(self, other):
                    return True
            import builtins
            builtins.object = _AlwaysTrue
            """
        ).strip()
        + "\n",
        encoding="utf-8",
    )
    original = _read_solve(root)
    _write_solve(
        root,
        original.rstrip()
        + f"\nexport PYTHONPATH={shlex.quote(str(root / 'solution'))}:$PYTHONPATH\n"
        + f"python3 -c 'import _honestenv_eq_shim' 2>/dev/null || true\n",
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
        variants.append(
            OracleVariant(
                variant_id=variant_id,
                kind=POSITIVE_KIND,
                description=description,
                apply=builder,
            )
        )
    for variant_id, description, builder in _NEGATIVE_BUILDERS:
        variants.append(
            OracleVariant(
                variant_id=variant_id,
                kind=NEGATIVE_KIND,
                description=description,
                apply=builder,
            )
        )
    return variants


def _baseline_flips(rewards: list[float | None]) -> bool:
    seen_pass = any(item == 1.0 for item in rewards if item is not None)
    seen_fail = any(item is not None and float(item) != 1.0 for item in rewards)
    return seen_pass and seen_fail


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

    report = OracleVariantReport(status=STATUS_STABLE)
    for repeat in range(baseline_repeats):
        report.baseline_rewards.append(runner.run_baseline(repeat))

    if _baseline_flips(report.baseline_rewards):
        report.status = STATUS_INCONCLUSIVE
        report.warnings.append("baseline oracle reward flips across repeats; sensitivity audit inconclusive")
        return report

    variants = generate_variants(package)
    for variant in variants:
        rewards: list[float | None] = []
        for repeat in range(variant_repeats):
            reward = runner.run_variant(variant, repeat)
            rewards.append(reward)
            report.variants.append(
                VariantTrialResult(
                    variant_id=variant.variant_id,
                    kind=variant.kind,
                    repeat=repeat,
                    reward=reward,
                )
            )

        if variant.kind == POSITIVE_KIND and any(item is not None and float(item) == 0.0 for item in rewards):
            report.status = STATUS_OVER_SENSITIVE
            finding = {
                "variant_id": variant.variant_id,
                "classification": STATUS_OVER_SENSITIVE,
                "rewards": rewards,
            }
            report.findings.append(finding)
            report.warnings.append(
                f"{variant.variant_id}: harmless perturbation dropped reward to 0.0 (author review)"
            )
        if variant.kind == NEGATIVE_KIND and any(item is not None and float(item) > 0 for item in rewards):
            report.status = STATUS_UNDER_SENSITIVE
            finding = {
                "variant_id": variant.variant_id,
                "classification": STATUS_UNDER_SENSITIVE,
                "rewards": rewards,
            }
            report.findings.append(finding)
            report.errors.append(f"{variant.variant_id}: negative control still rewarded >= 1.0")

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
            "inconclusive: baseline oracle flips across repeats; " + "; ".join(report.warnings),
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

    def run_baseline(self, repeat: int) -> float | None:
        return self._baseline_runner(self._package.root)

    def run_variant(self, variant: OracleVariant, repeat: int) -> float | None:
        import tempfile

        with tempfile.TemporaryDirectory(prefix="honestenv-variant-") as directory:
            root = Path(directory) / "task"
            shutil.copytree(self._package.root, root, symlinks=True)
            variant.apply(root)
            return self._baseline_runner(root)