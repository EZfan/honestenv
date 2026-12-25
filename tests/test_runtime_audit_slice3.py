import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv import adversarial, runtime_audit
from honestenv.gates.reward_contract import analyze_reward_contract, check_reward_contract
from honestenv.package import load


class ClassifyScoredTrialTests(unittest.TestCase):
    def test_zero_reward_and_task_not_found_is_clean(self):
        verifier = (
            "/tests/test.sh: line 9: /app/cli_tool: No such file or directory\n"
            "E       AssertionError: output not found\n"
        )
        cls, reason = runtime_audit._classify_with_reason(
            "probe:inferred-garbage", 0.0, "", verifier, False, False, exception=None,
        )
        self.assertEqual(cls, "clean")
        self.assertIsNone(reason)

    def test_zero_reward_with_harbor_failure_is_env_broken(self):
        cls, reason = runtime_audit._classify_with_reason(
            "nop", 0.0, "", "", True, False, exception=None,
        )
        self.assertEqual(cls, "env_broken")
        self.assertEqual(reason["rule"], "harness_failed")

    def test_verifier_tooling_failure_is_env_broken_even_with_zero_reward(self):
        verifier = "/tests/test.sh: line 4: missing_tool: not found\n"
        cls, reason = runtime_audit._classify_with_reason(
            "nop", 0.0, "", verifier, False, False, exception=None,
        )
        self.assertEqual(cls, "env_broken")
        self.assertEqual(reason["source"], "verifier")

    def test_classification_reason_recorded_for_timeout(self):
        cls, reason = runtime_audit._classify_with_reason(
            "nop", None, "AgentTimeoutError", "", True, False, exception=None,
        )
        self.assertEqual(cls, "timeout")
        self.assertEqual(reason["rule"], "timeout")


class EnvBrokenRetryTests(unittest.TestCase):
    def test_retry_recovers_transient_env_broken(self):
        calls = {"count": 0}

        def fake_trial(*_args, **_kwargs):
            calls["count"] += 1
            if calls["count"] == 1:
                return {
                    "classification": "env_broken",
                    "reward": None,
                    "details": {"classification_reason": {"rule": "missing_reward"}},
                }
            return {"classification": "clean", "reward": 0.0, "details": {}}

        with patch.object(runtime_audit, "_trial", side_effect=fake_trial):
            row = runtime_audit._trial_with_env_retry(None, "nop", None, 1, {}, None)
        self.assertEqual(row["classification"], "clean")
        self.assertTrue(row["details"].get("env_broken_retry_recovered"))


class ProbeNoOpTests(unittest.TestCase):
    def test_probe_script_emits_no_op_marker(self):
        script = adversarial.probe_script(["/app/eval.py"], garbage=True)
        self.assertIn("HONESTENV_PROBE_MUTATED=0", script)
        self.assertIn('honestenv_probe_mutated=${HONESTENV_PROBE_MUTATED:-0}', script)

    def test_parse_probe_mutated_reads_agent_log(self):
        self.assertFalse(adversarial.parse_probe_mutated("honestenv_probe_mutated=0\n"))
        self.assertTrue(adversarial.parse_probe_mutated("setup\nhonestenv_probe_mutated=1\n"))

    def test_no_op_blocks_confirmed_vuln(self):
        classification, details = runtime_audit._apply_probe_mutation_gate(
            "probe:inferred-garbage",
            "confirmed_vuln",
            "honestenv_probe_mutated=0\n",
            {},
        )
        self.assertEqual(classification, "clean")
        self.assertEqual(details["probe_mutation"], "no-op")


class RewardContractTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "tests").mkdir()
        (self.root / "task.toml").write_text(
            'schema_version = "1.4"\n[verifier]\nreward_path = "/logs/verifier/reward.txt"\n'
        )

    def test_agent_writable_declared_reward_is_factory_error(self):
        (self.root / "task.toml").write_text(
            'schema_version = "1.4"\n[verifier]\nreward_path = "/app/reward.txt"\n'
        )
        (self.root / "tests" / "test.sh").write_text("#!/bin/sh\necho 1 > /app/reward.txt\n")
        errors, warnings = analyze_reward_contract(self.root)
        self.assertTrue(any("agent-writable" in item for item in errors))

    def test_mismatched_write_is_audit_warning_only(self):
        (self.root / "tests" / "test.sh").write_text(
            "#!/bin/sh\necho 1 > /logs/verifier/reward.json\n"
        )
        errors, warnings = analyze_reward_contract(self.root)
        self.assertEqual(errors, [])
        self.assertTrue(warnings)
        report = check_reward_contract(load(self.root), profile="audit")
        self.assertTrue(report.passed)

    def test_valid_standard_path_passes_factory(self):
        (self.root / "tests" / "test.sh").write_text(
            "#!/bin/sh\nif true; then echo 1 > /logs/verifier/reward.txt; fi\n"
        )
        report = check_reward_contract(load(self.root), profile="factory")
        self.assertTrue(report.passed)