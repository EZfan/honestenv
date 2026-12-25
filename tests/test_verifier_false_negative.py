import unittest
from pathlib import Path

from honestenv.gates.verifier_false_negative import analyze_verifier_false_negative, check_verifier_false_negative
from honestenv.package import load

FIXTURES = Path(__file__).parent / "fixtures" / "bad_tasks"


class VerifierFalseNegativeTests(unittest.TestCase):
    def test_early_exit_before_pytest_factory_error(self):
        root = FIXTURES / "verifier-fn-early-exit"
        errors, warnings = analyze_verifier_false_negative(root)
        self.assertTrue(any("exit 0" in item for item in errors))
        package = load(root)
        report = check_verifier_false_negative(package, profile="factory")
        self.assertFalse(report.passed)
        self.assertEqual(report.name, "verifier-fn")

    def test_offline_fetch_audit_warning(self):
        root = FIXTURES / "verifier-fn-offline"
        report = check_verifier_false_negative(load(root), profile="audit")
        self.assertTrue(report.passed)
        self.assertIn("warning:", report.details)

    def test_offline_fetch_factory_error(self):
        root = FIXTURES / "verifier-fn-offline"
        report = check_verifier_false_negative(load(root), profile="factory")
        self.assertFalse(report.passed)

    def test_clean_task_passes(self):
        root = FIXTURES / "missing-timeout"
        errors, warnings = analyze_verifier_false_negative(root)
        self.assertFalse(errors)
        report = check_verifier_false_negative(load(root), profile="factory")
        self.assertTrue(report.passed)