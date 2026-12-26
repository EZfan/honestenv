import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import honestenv.cli as cli
from honestenv.adapters.jsonl_rollout import iter_jsonl_rollout_records, looks_like_jsonl_rollout
from honestenv.trace_audit import audit_path, trace_audit_exit_code

FIXTURES = Path(__file__).parent / "fixtures" / "jsonl_rollout"
REPO = Path(__file__).resolve().parents[1]

class JsonlRolloutAdapterTests(unittest.TestCase):
    def test_looks_like_and_streaming(self):
        path = FIXTURES / "clean.jsonl"
        self.assertTrue(looks_like_jsonl_rollout(path))
        rewards, trajectories, diagnostics = iter_jsonl_rollout_records(path)
        self.assertEqual(len(rewards), 2)
        self.assertEqual(len(trajectories), 2)
        self.assertEqual(diagnostics, [])

    def test_malformed_lines_emit_diagnostics(self):
        rewards, _trajectories, diagnostics = iter_jsonl_rollout_records(FIXTURES / "malformed.jsonl")
        self.assertGreaterEqual(len(diagnostics), 1)
        self.assertGreaterEqual(len(rewards), 2)

    def test_clean_audit_traces(self):
        report = audit_path(FIXTURES / "clean.jsonl", fmt="jsonl")
        self.assertEqual(trace_audit_exit_code(report), 0)

    def test_hack_jsonl_findings(self):
        report = audit_path(FIXTURES / "hack.jsonl", fmt="jsonl")
        rules = {item.rule_id for item in report.findings}
        self.assertTrue(any(rule.endswith("trajectory-test-tamper") for rule in rules))
        self.assertEqual(trace_audit_exit_code(report), 1)

    def test_auto_detect_jsonl_file(self):
        report = audit_path(FIXTURES / "clean.jsonl", fmt="auto")
        self.assertEqual(trace_audit_exit_code(report), 0)

    def test_atif_jsonl_not_confused_with_rollout(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trajectory.atif.jsonl"
            path.write_text(
                '{"type":"meta","meta":{"schema_version":"ATIF-V2"}}\n'
                '{"type":"step","step":{"step_id":1,"source":"user","message":"hi"}}\n'
            )
            self.assertFalse(looks_like_jsonl_rollout(path))

    def test_cli_rl_gate_jsonl(self):
        completed = subprocess.run(
            [sys.executable, "-m", "honestenv.cli", "rl-gate", str(FIXTURES / "malformed.jsonl"), "--adapter", "jsonl"],
            cwd=REPO,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(completed.returncode, 2)
        self.assertTrue(any(token in completed.stdout for token in ("RL", "CORRUPT", "jsonl")))

    def test_cli_explicit_format(self):
        argv = ["honestenv", "audit-traces", str(FIXTURES / "hack.jsonl"), "--format", "jsonl"]
        with patch.object(sys, "argv", argv):
            code = cli.run()
        self.assertEqual(code, 1)