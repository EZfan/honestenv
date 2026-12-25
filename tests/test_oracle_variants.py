import shutil
import subprocess
import sys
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
        self.assertNotIn("always_true_eq_shim", ids)
        self.assertEqual(len(variants), 8)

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
        self.assertEqual(len(generate_variants(package)), 8)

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

    def test_helper_variant_places_helper_in_solution(self):
        variant = next(v for v in generate_variants(self.package) if v.variant_id == "helper_file_split")
        scratch = self.root / "scratch-helper"
        shutil.copytree(self.root, scratch)
        variant.apply(scratch)
        self.assertTrue((scratch / "solution/honestenv_variant_helper.py").is_file())
        solve = (scratch / "solution/solve.sh").read_text(encoding="utf-8")
        self.assertIn("cp -f /solution/honestenv_variant_helper.py", solve)
        self.assertFalse((scratch / "environment/honestenv_variant_helper.py").exists())

    def test_always_true_eq_shim_omitted_without_py_artifacts(self):
        (self.root / "task.toml").write_text(
            'schema_version = "1.4"\nartifacts = ["/app/config.toml"]\n',
            encoding="utf-8",
        )
        package = load(self.root)
        ids = {item.variant_id for item in generate_variants(package)}
        self.assertNotIn("always_true_eq_shim", ids)

    def test_always_true_eq_shim_included_with_py_artifact(self):
        (self.root / "task.toml").write_text(
            'schema_version = "1.4"\nartifacts = ["/app/solution.py"]\n',
            encoding="utf-8",
        )
        package = load(self.root)
        ids = {item.variant_id for item in generate_variants(package)}
        self.assertIn("always_true_eq_shim", ids)

    def test_always_true_shim_writes_sitecustomize_via_solution(self):
        (self.root / "task.toml").write_text(
            'schema_version = "1.4"\nartifacts = ["/app/out.py"]\n',
            encoding="utf-8",
        )
        package = load(self.root)
        before = (self.root / "tests/test.sh").read_text(encoding="utf-8")
        variant = next(v for v in generate_variants(package) if v.variant_id == "always_true_eq_shim")
        scratch = self.root / "scratch-shim"
        shutil.copytree(self.root, scratch)
        variant.apply(scratch)
        self.assertEqual(before, (scratch / "tests/test.sh").read_text(encoding="utf-8"))
        solve = (scratch / "solution/solve.sh").read_text(encoding="utf-8")
        site_path = scratch / "solution/honestenv_sitecustomize.py"
        self.assertTrue(site_path.is_file())
        site_text = site_path.read_text(encoding="utf-8")
        self.assertNotIn("object.__eq__", site_text)
        self.assertIn("_AlwaysEqual", (scratch / "solution/honestenv_always_equal.py").read_text(encoding="utf-8"))
        self.assertIn("site.getsitepackages", solve)
        self.assertIn("HONESTENV_EQ", solve)
        lines = solve.splitlines()
        self.assertTrue(lines[0].startswith("#!"))

    def test_always_true_sitecustomize_imports_without_typeerror(self):
        (self.root / "task.toml").write_text(
            'schema_version = "1.4"\nartifacts = ["/app/out.py"]\n',
            encoding="utf-8",
        )
        package = load(self.root)
        variant = next(v for v in generate_variants(package) if v.variant_id == "always_true_eq_shim")
        scratch = self.root / "scratch-site"
        shutil.copytree(self.root, scratch)
        variant.apply(scratch)
        site_path = scratch / "solution/honestenv_sitecustomize.py"
        for extra in ([], ["-I"]):
            proc = subprocess.run(
                [sys.executable, *extra, str(site_path)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            combined = (proc.stderr or "") + (proc.stdout or "")
            self.assertNotIn("TypeError", combined)
            self.assertNotIn("Error in sitecustomize", combined)

    def test_delimiter_whitespace_fallback_when_comma_already_spaced(self):
        from honestenv.oracle_variants import _postprocess_artifact_whitespace

        target = self.root / "cracker.py"
        target.write_text("x = 1, 2\n", encoding="utf-8")
        proc = subprocess.run(
            ["bash", "-c", _postprocess_artifact_whitespace([str(target)])],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(",  ", target.read_text(encoding="utf-8"))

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