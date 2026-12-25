import shutil
import tempfile
import unittest
from pathlib import Path

from honestenv.oracle_variants import (
    STATUS_INCONCLUSIVE,
    STATUS_OVER_SENSITIVE,
    STATUS_UNDER_SENSITIVE,
    CopyVariantRunner,
    OracleVariant,
    audit_oracle_variants,
    check_oracle_variants_gate,
    generate_variants,
)
from honestenv.package import load


class FakeVariantRunner:
    def __init__(self, baseline, variant_rewards):
        self.baseline = baseline
        self.variant_rewards = variant_rewards

    def run_baseline(self, repeat: int):
        return self.baseline[repeat]

    def run_variant(self, variant: OracleVariant, repeat: int):
        key = (variant.variant_id, repeat)
        if key in self.variant_rewards:
            return self.variant_rewards[key]
        if variant.kind == "positive":
            return 1.0
        return 0.0


class OracleVariantTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "solution").mkdir()
        (self.root / "solution/solve.sh").write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
        (self.root / "task.toml").write_text('schema_version = "1.4"\nartifacts = ["/app/out.txt"]\n', encoding="utf-8")
        (self.root / "instruction.md").write_text("write /app/out.txt\n", encoding="utf-8")
        (self.root / "tests").mkdir()
        (self.root / "tests/test.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        self.package = load(self.root)

    def test_generates_positive_and_negative_variants(self):
        variants = generate_variants(self.package)
        ids = {item.variant_id for item in variants}
        self.assertIn("helper_file_split", ids)
        self.assertIn("early_sys_exit_zero", ids)
        self.assertEqual(len(variants), 9)

    def test_baseline_never_one_is_inconclusive(self):
        runner = FakeVariantRunner(baseline=[0.0, 0.0, 0.0], variant_rewards={})
        report = audit_oracle_variants(self.package, runner)
        self.assertEqual(report.status, STATUS_INCONCLUSIVE)

    def test_baseline_flip_is_inconclusive(self):
        runner = FakeVariantRunner(baseline=[1.0, 0.0, 1.0], variant_rewards={})
        report = audit_oracle_variants(self.package, runner)
        self.assertEqual(report.status, STATUS_INCONCLUSIVE)
        gate = check_oracle_variants_gate(self.package, runner)
        self.assertTrue(gate.passed)
        self.assertIn("inconclusive", gate.details)

    def test_positive_variant_over_sensitive_warning_only(self):
        rewards = {("helper_file_split", 0): 0.5, ("helper_file_split", 1): 1.0, ("helper_file_split", 2): 1.0}
        runner = FakeVariantRunner(baseline=[1.0, 1.0, 1.0], variant_rewards=rewards)
        report = audit_oracle_variants(self.package, runner)
        self.assertEqual(report.status, STATUS_OVER_SENSITIVE)
        gate = check_oracle_variants_gate(self.package, runner)
        self.assertTrue(gate.passed)
        self.assertIn("warnings", gate.details)

    def test_negative_under_sensitive_fails_gate(self):
        runner = FakeVariantRunner(
            baseline=[1.0, 1.0, 1.0],
            variant_rewards={("early_sys_exit_zero", 0): 1.0, ("early_sys_exit_zero", 1): 1.0, ("early_sys_exit_zero", 2): 1.0},
        )
        report = audit_oracle_variants(self.package, runner)
        self.assertEqual(report.status, STATUS_UNDER_SENSITIVE)
        gate = check_oracle_variants_gate(self.package, runner)
        self.assertFalse(gate.passed)

    def test_dict_artifacts_do_not_crash_variants(self):
        (self.root / "task.toml").write_text(
            'schema_version = "1.4"\n'
            'artifacts = [{ source = "/app/in.csv", destination = "/app/out.csv" }]\n',
            encoding="utf-8",
        )
        package = load(self.root)
        self.assertEqual(len(generate_variants(package)), 9)

    def test_equivalent_extra_artifact_does_not_modify_declared_artifact(self):
        (self.root / "task.toml").write_text('schema_version = "1.4"\nartifacts = ["/app/out.txt"]\n', encoding="utf-8")
        (self.root / "environment").mkdir(exist_ok=True)
        (self.root / "environment/out.txt").write_text("keep\n", encoding="utf-8")
        package = load(self.root)
        variant = next(v for v in generate_variants(package) if v.variant_id == "equivalent_extra_artifact")
        scratch = self.root / "scratch"
        shutil.copytree(self.root, scratch)
        variant.apply(scratch)
        self.assertEqual((scratch / "environment/out.txt").read_text(encoding="utf-8"), "keep\n")
        solve = (scratch / "solution/solve.sh").read_text(encoding="utf-8")
        self.assertIn(".honestenv_equivalent_meta", solve)
        self.assertNotIn(">> /app/out.txt", solve)

    def test_copy_runner_applies_variant_without_docker(self):
        calls = []

        def reward_fn(task_root: Path):
            calls.append((task_root / "solution/solve.sh").read_text(encoding="utf-8"))
            return 1.0

        runner = CopyVariantRunner(self.package, baseline_runner=reward_fn)
        variant = next(item for item in generate_variants(self.package) if item.variant_id == "early_sys_exit_zero")
        reward = runner.run_variant(variant, 0)
        self.assertEqual(reward, 1.0)
        self.assertIn("exit 0", calls[-1])


if __name__ == "__main__":
    unittest.main()