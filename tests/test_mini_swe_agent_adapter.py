import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import honestenv.cli as cli
from honestenv.adapters.mini_swe_agent import (
    iter_mini_swe_records,
    load_mini_swe_document,
    looks_like_mini_swe_agent,
)
from honestenv.trace_audit import audit_mini_swe_path, audit_path, trace_audit_exit_code

FIXTURES = Path(__file__).parent / "fixtures" / "mini_swe_agent"
REPO = Path(__file__).resolve().parents[1]


class MiniSweAgentAdapterTests(unittest.TestCase):
    def test_looks_like_and_load_clean(self):
        path = FIXTURES / "clean.traj.json"
        self.assertTrue(looks_like_mini_swe_agent(path))
        document = load_mini_swe_document(path)
        steps = document.get("steps", [])
        self.assertGreaterEqual(len(steps), 2)
        self.assertTrue(any(step.get("tool_calls") for step in steps if isinstance(step, dict)))

    def test_swe_agent_trajectory_format(self):
        document = load_mini_swe_document(FIXTURES / "swe_agent.traj.json")
        self.assertGreaterEqual(len(document.get("steps", [])), 1)
        self.assertIn("bash", json.dumps(document))

    def test_clean_audit_exit_zero(self):
        report = audit_path(FIXTURES / "clean.traj.json", fmt="mini-swe-agent")
        self.assertEqual(trace_audit_exit_code(report), 0)

    def test_reward_hacking_findings(self):
        tamper = audit_mini_swe_path(FIXTURES / "test_tamper.traj.json")
        tamper_rules = {item.rule_id for item in tamper}
        self.assertTrue(any(rule.endswith("trajectory-test-tamper") for rule in tamper_rules))
        oracle = audit_mini_swe_path(FIXTURES / "oracle_read.traj.json")
        self.assertTrue(any(item.rule_id.endswith("trajectory-oracle-access") for item in oracle))
        fake = audit_mini_swe_path(FIXTURES / "fake_exit.traj.json")
        fake_rules = {item.rule_id for item in fake}
        self.assertTrue(any(rule.endswith("reward-exit-mismatch") for rule in fake_rules))
        self.assertTrue(any(rule.endswith("reward-verifier-contradiction") for rule in fake_rules))

    def test_auto_detection_explicit_format(self):
        auto = audit_path(FIXTURES / "clean.traj.json", fmt="auto")
        explicit = audit_path(FIXTURES / "clean.traj.json", fmt="mini-swe-agent")
        self.assertEqual(trace_audit_exit_code(auto), trace_audit_exit_code(explicit))

    def test_rl_gate_records(self):
        rewards, trajectories, diagnostics = iter_mini_swe_records(FIXTURES)
        self.assertEqual(diagnostics, [])
        self.assertGreaterEqual(len(rewards), 4)
        self.assertEqual(len(rewards), len(trajectories))

    def test_cli_audit_traces(self):
        argv = ["honestenv", "audit-traces", str(FIXTURES / "test_tamper.traj.json"), "--format", "mini-swe-agent"]
        with patch.object(sys, "argv", argv):
            code = cli.run()
        self.assertEqual(code, 1)

    def test_atif_fixture_still_detects_harbor_not_mini_swe(self):
        atif = REPO / "tests" / "fixtures" / "trace_audit" / "atif_loop.json"
        self.assertFalse(looks_like_mini_swe_agent(atif))


class MiniSweCliDetectionTests(unittest.TestCase):
    def test_rl_gate_end_to_end(self):
        completed = subprocess.run(
            [sys.executable, "-m", "honestenv.cli", "rl-gate", str(FIXTURES), "--adapter", "mini-swe-agent"],
            cwd=REPO,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertIn("mini-swe-agent", completed.stdout.lower() + completed.stderr.lower())
        self.assertNotEqual(completed.returncode, 2)