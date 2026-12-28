import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import honestenv.cli as cli
from honestenv.adapters.inspect_ai import InspectEvalError, read_inspect_eval
from honestenv.rl_gate import (
    RLGateInputError,
    rl_gate_exit_code,
    run_rl_gate,
)

FIXTURES = Path(__file__).parent / "fixtures" / "rl_gate"


class RlGateTests(unittest.TestCase):
    def test_rl001_non_finite_harbor(self):
        report = run_rl_gate(FIXTURES / "harbor_nan", adapter="harbor")
        rules = {f.rule_id for f in report.findings}
        self.assertIn("RL001", rules)
        self.assertEqual(rl_gate_exit_code(report), 1)

    def test_rl003_strict_equality_not_epsilon(self):
        from honestenv.adapters.types import RewardRecord
        from honestenv.rl_gate import _check_rl003

        records = [
            RewardRecord("a", "rewards", "p", "1", 1.0, reward_numeric=1.0, reward_kind="float"),
            RewardRecord("b", "rewards", "p", "2", 1.0000001, reward_numeric=1.0000001, reward_kind="float"),
        ]
        self.assertEqual(_check_rl003(records, max_uniform_group_ratio=0.5, strict=False), [])

    def test_rl003_uniform_group_warning(self):
        report = run_rl_gate(FIXTURES / "harbor_uniform", adapter="harbor", max_uniform_group_ratio=0.5)
        self.assertTrue(any(f.rule_id == "RL003" for f in report.findings))

    def test_rl005_reward_flip(self):
        report = run_rl_gate(FIXTURES / "harbor_flip", adapter="harbor")
        self.assertTrue(any(f.rule_id == "RL005" for f in report.findings))

    def test_rl006_trajectory_integrity(self):
        report = run_rl_gate(FIXTURES / "harbor_traj_bad", adapter="harbor")
        rules = {f.rule_id for f in report.findings}
        self.assertIn("RL006", rules)

    def test_rl008_export_integrity(self):
        report = run_rl_gate(FIXTURES / "harbor_invalid_export", adapter="harbor")
        rules = {f.rule_id for f in report.findings}
        self.assertIn("RL008", rules)

    def test_inspect_adapter_timeout_status_infra_masked(self):
        from honestenv.reward_validity import build_ledger, classify_reward_record

        with tempfile.TemporaryDirectory() as tmp:
            eval_path = Path(tmp) / "timeout.eval"
            sample = {
                "id": "t1",
                "epoch": 1,
                "status": "timeout",
                "error": None,
                "scores": {"accuracy": {"value": 0.0}},
                "metadata": {"prompt_id": "p1"},
            }
            import zipfile

            with zipfile.ZipFile(eval_path, "w") as zf:
                zf.writestr("header.json", json.dumps({"version": 2}))
                zf.writestr("samples/t1_epoch_1.json", json.dumps(sample))
            records = read_inspect_eval(eval_path)
            entry = classify_reward_record(records[0])
            self.assertEqual(entry.state, "infra_masked")
            entries, counts = build_ledger(records)
            self.assertEqual(counts["infra_masked"], 1)

    def test_inspect_success_connection_reset_stays_valid(self):
        from honestenv.reward_validity import classify_reward_record

        with tempfile.TemporaryDirectory() as tmp:
            eval_path = Path(tmp) / "success.eval"
            sample = {
                "id": "ok",
                "epoch": 1,
                "status": "success",
                "error": {"message": "connection reset earlier, retried"},
                "scores": {"accuracy": {"value": 1.0}},
                "metadata": {"prompt_id": "p1"},
            }
            import zipfile

            with zipfile.ZipFile(eval_path, "w") as zf:
                zf.writestr("header.json", json.dumps({"version": 2}))
                zf.writestr("samples/ok_epoch_1.json", json.dumps(sample))
            records = read_inspect_eval(eval_path)
            entry = classify_reward_record(records[0])
            self.assertEqual(entry.state, "valid")
            report = run_rl_gate(eval_path, adapter="inspect")
            self.assertFalse(any(f.rule_id == "RL009" for f in report.findings))

    def test_traces_jsonl_messages_and_trace_dict_adapter_compat(self):
        from honestenv.adapters.verifiers import looks_like_verifiers

        with tempfile.TemporaryDirectory() as tmp:
            verifiers_path = Path(tmp) / "traces.jsonl"
            verifiers_path.write_text(
                json.dumps(
                    {
                        "id": "v1",
                        "trace": {"ok": True},
                        "reward": 1.0,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            self.assertTrue(looks_like_verifiers(verifiers_path))
            jsonl_path = Path(tmp) / "rollout_traces.jsonl"
            jsonl_path.write_text(
                json.dumps(
                    {
                        "id": "j1",
                        "messages": [{"role": "user", "content": "hi"}],
                        "trace": {"ok": True},
                        "reward_valid": False,
                        "reward": 1.0,
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            self.assertFalse(looks_like_verifiers(jsonl_path))

    def test_traces_jsonl_reward_valid_false_stays_jsonl_rl008(self):
        from honestenv.adapters.verifiers import looks_like_verifiers

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "traces.jsonl"
            line = {
                "id": "rollout-1",
                "messages": [{"role": "user", "content": "go"}],
                "reward_valid": False,
                "reward": 1.0,
            }
            path.write_text(json.dumps(line) + "\n", encoding="utf-8")
            self.assertFalse(looks_like_verifiers(path))
            report = run_rl_gate(path, adapter="auto")
            self.assertTrue(any(f.rule_id == "RL008" for f in report.findings))

    def test_verifier_timeout_exclusion_rl009_alert(self):
        from honestenv.adapters.types import RewardRecord
        from honestenv.reward_validity import build_ledger, compute_denominator_drift
        from honestenv.rl_gate import _check_rl009

        records = [
            RewardRecord(
                "s",
                "test",
                "p",
                "1",
                None,
                reward_numeric=None,
                reward_kind="none",
                extra={"verifier_timeout_exclusion": True},
            )
        ]
        entries, _ = build_ledger(records)
        drift = compute_denominator_drift(entries, records)
        findings = _check_rl009(entries, drift, strict=False)
        self.assertTrue(any("Verifier-timeout" in f.message for f in findings))

    def test_inspect_v2_zip_fallback(self):
        records = read_inspect_eval(FIXTURES / "inspect_v2.eval")
        self.assertEqual(len(records), 2)
        report = run_rl_gate(FIXTURES / "inspect_v2.eval", adapter="inspect")
        self.assertTrue(any(f.rule_id == "RL001" for f in report.findings))

    def test_inspect_v3_chunked_shell(self):
        records = read_inspect_eval(FIXTURES / "inspect_v3_chunked.eval")
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].reward_numeric, 0.5)

    def test_inspect_corrupt_exit_2(self):
        with self.assertRaises(InspectEvalError):
            read_inspect_eval(FIXTURES / "inspect_corrupt.eval")
        with tempfile.TemporaryDirectory() as tmp:
            code = subprocess.run(
                [sys.executable, "-m", "honestenv.cli", "rl-gate", str(FIXTURES / "inspect_corrupt.eval"), "--adapter", "inspect"],
                cwd=Path(__file__).resolve().parents[1],
                capture_output=True,
                text=True,
            ).returncode
        self.assertEqual(code, 2)

    def test_swebench_adapter(self):
        report = run_rl_gate(FIXTURES / "swebench", adapter="swebench")
        self.assertGreater(report.sample_count, 0)
        self.assertTrue(any(f.rule_id == "SWB001" for f in report.findings))

    def test_rewards_rl002_schema_mismatch(self):
        report = run_rl_gate(FIXTURES / "rewards.jsonl", adapter="rewards")
        self.assertTrue(any(f.rule_id == "RL002" for f in report.findings))

    def test_rl004_skyrl_config(self):
        from honestenv.train_config import load_train_config

        train = load_train_config(FIXTURES / "skyrl_config.json", framework="skyrl")
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            (trial / "trial.log").write_text("AgentTimeoutError: agent timed out\n")
            report = run_rl_gate(trial, adapter="harbor", train_config=train)
        self.assertTrue(any(f.rule_id == "RL004" for f in report.findings))

    def test_strict_warnings_fail(self):
        report = run_rl_gate(FIXTURES / "harbor_uniform", adapter="harbor", max_uniform_group_ratio=0.0)
        self.assertEqual(rl_gate_exit_code(report), 0)
        self.assertEqual(rl_gate_exit_code(report, strict=True), 1)

    def test_cli_markdown_and_json_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_md = Path(tmp) / "out.md"
            argv = [
                "honestenv",
                "rl-gate",
                str(FIXTURES / "harbor_nan"),
                "--adapter",
                "harbor",
                "--format",
                "markdown",
                "--out",
                str(out_md),
            ]
            with patch.object(sys, "argv", argv):
                code = cli.run()
            self.assertEqual(code, 1)
            self.assertIn("RL001", out_md.read_text())

    def test_empty_path_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RLGateInputError):
                run_rl_gate(Path(tmp) / "missing", adapter="harbor")

    def test_verifiers_adapter_autodetect(self):
        report = run_rl_gate(FIXTURES / "traces.jsonl")
        self.assertEqual(report.adapter, "verifiers")
        self.assertIn("counts", report.reward_validity_ledger)
        self.assertIn("denominator_drift", report.denominator_drift)

    def test_reward_validity_ledger_in_as_dict(self):
        report = run_rl_gate(FIXTURES / "traces.jsonl")
        payload = report.as_dict()
        self.assertIn("reward_validity_ledger", payload)
        self.assertIn("denominator_drift", payload)

    def test_rl009_denominator_drift_finding(self):
        report = run_rl_gate(FIXTURES / "traces.jsonl")
        rules = {item.rule_id for item in report.findings}
        self.assertIn("RL009", rules)

    def test_render_markdown_includes_drift(self):
        report = run_rl_gate(FIXTURES / "traces.jsonl")
        from honestenv.rl_gate import render_rl_gate_markdown

        text = render_rl_gate_markdown(report)
        self.assertIn("Denominator drift", text)