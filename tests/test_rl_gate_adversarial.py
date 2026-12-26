import json
import math
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import honestenv.cli as cli
from honestenv.adapters.inspect_ai import InspectEvalError, read_inspect_eval
from honestenv.adapters.reward_values import canonical_reward_token, reward_kind_and_numeric
from honestenv.adapters.types import RewardRecord
from honestenv.rl_gate import (
    _check_rl003,
    _check_rl005,
    rl_gate_exit_code,
    run_rl_gate,
)

FIXTURES = Path(__file__).parent / "fixtures" / "rl_gate"


class RlGateAdversarialTests(unittest.TestCase):
    def test_rl001_nested_dict_nan(self):
        _, _, keys = reward_kind_and_numeric({"reward": float("nan")})
        self.assertEqual(reward_kind_and_numeric({"reward": float("nan")})[0], "non_finite")
        self.assertEqual(reward_kind_and_numeric({"accuracy": float("nan"), "f1": 1.0})[0], "non_finite")
        self.assertEqual(reward_kind_and_numeric([1.0, float("nan")])[0], "non_finite")
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "verifier").mkdir()
            (trial / "verifier" / "reward.json").write_text(json.dumps({"accuracy": float("nan"), "f1": 1.0}))
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 0.0}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertIn("RL001", {f.rule_id for f in report.findings})
        self.assertEqual(rl_gate_exit_code(report), 1)

    def test_rl002_reward_txt_json_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "verifier").mkdir()
            (trial / "verifier" / "reward.txt").write_text("0.0\n")
            (trial / "verifier" / "reward.json").write_text(json.dumps({"reward": 1.0}))
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertTrue(any(f.rule_id == "RL002" and "reward.txt" in f.message for f in report.findings))

    def test_rl003_dict_values_not_keys(self):
        records = [
            RewardRecord("a", "h", "p", "1", {"reward": 0.0}, reward_kind="dict"),
            RewardRecord("b", "h", "p", "2", {"reward": 1.0}, reward_kind="dict"),
        ]
        self.assertEqual(_check_rl003(records, max_uniform_group_ratio=0.5, strict=False), [])

    def test_rl005_dict_rewards_no_crash(self):
        records = [
            RewardRecord("a", "h", "p", "1", {"reward": 0.0}, output_hash="abc", reward_kind="dict"),
            RewardRecord("b", "h", "p", "2", {"reward": 1.0}, output_hash="abc", reward_kind="dict"),
        ]
        findings = _check_rl005(records)
        self.assertEqual(len(findings), 1)

    def test_rl005_strips_numeric_newlines(self):
        self.assertEqual(canonical_reward_token("1.0\n"), canonical_reward_token("1.0"))
        records = [
            RewardRecord("a", "h", "p", "1", "1.0\n", output_hash="same"),
            RewardRecord("b", "h", "p", "2", "1.0", output_hash="same"),
        ]
        self.assertEqual(_check_rl005(records), [])

    def test_rl006_atif_dict_arguments_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "agent").mkdir()
            (trial / "agent" / "trajectory.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "agent": {"name": "a"},
                        "steps": [
                            {
                                "source": "agent",
                                "tool_calls": [
                                    {"function_name": "bash", "arguments": {"cmd": "echo hi"}},
                                ],
                            }
                        ],
                    }
                )
            )
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertFalse(any("arguments must be a JSON string" in f.message for f in report.findings))

    def test_rl006_metrics_logprobs_on_text_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "agent").mkdir()
            (trial / "agent" / "trajectory.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "agent": {"name": "a"},
                        "metadata": {"requires_logprobs": True},
                        "steps": [{"source": "agent", "content": "hello"}],
                    }
                )
            )
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            from honestenv.train_config import TrainConfig

            report = run_rl_gate(
                trial,
                adapter="harbor",
                train_config=TrainConfig(framework="verl", path="x", requires_logprobs=True),
            )
        self.assertTrue(any(f.rule_id == "RL006" and "logprob" in f.message.lower() for f in report.findings))

    def test_rl008_subagent_ref_and_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "agent").mkdir()
            (trial / "agent" / "trajectory.atif.jsonl").write_text(
                json.dumps(
                    {
                        "type": "meta",
                        "meta": {"schema_version": "ATIF-v2.0"},
                    }
                )
                + "\n"
                + json.dumps(
                    {
                        "type": "step",
                        "step": {
                            "source": "agent",
                            "observation": {
                                "results": [
                                    {"subagent_trajectory_ref": [{"trajectory_id": "sub-missing"}]}
                                ]
                            },
                        },
                    }
                )
                + "\n"
            )
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertTrue(any(f.rule_id == "RL008" and "subagent" in f.message.lower() for f in report.findings))

    def test_corrupt_result_json_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "verifier").mkdir()
            (trial / "verifier" / "reward.txt").write_text("nan\n")
            (trial / "result.json").write_text("{not-json")
            report = run_rl_gate(trial, adapter="harbor")
        self.assertTrue(any(f.rule_id == "RLCORRUPT" for f in report.findings))
        self.assertTrue(any(f.rule_id == "RL001" for f in report.findings))

    def test_inspect_crc_corrupt_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            corrupt = Path(tmp) / "corrupt.eval"
            with zipfile.ZipFile(corrupt, "w") as zf:
                zf.writestr("header.json", json.dumps({"version": 2}))
                zf.writestr(
                    "samples/x_epoch_1.json",
                    json.dumps(
                        {"id": "x", "epoch": 1, "target": "y", "input": "z", "scores": {"a": {"value": 1.0}}}
                    ),
                )
            data = bytearray(corrupt.read_bytes())
            data[len(data) // 2] ^= 0xFF
            corrupt.write_bytes(data)
            with self.assertRaises(InspectEvalError):
                read_inspect_eval(corrupt)
            code = subprocess.run(
                [sys.executable, "-m", "honestenv.cli", "rl-gate", str(corrupt), "--adapter", "inspect"],
                cwd=Path(__file__).resolve().parents[1],
                capture_output=True,
                text=True,
            ).returncode
            self.assertEqual(code, 2)

    def test_swebench_normal_pytest_not_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            inst = Path(tmp) / "run1" / "model__x" / "inst__1"
            inst.mkdir(parents=True)
            (inst / "report.json").write_text(json.dumps({"inst__1": {"resolved": True}}))
            (inst / "test_output.txt").write_text("===== 1 passed in 0.1s =====\nshort test summary info\n")
            (inst / "run_instance.log").write_text("patch applied ok\n")
            report = run_rl_gate(Path(tmp) / "run1", adapter="swebench")
        self.assertFalse(any(f.rule_id == "SWB001" and "nested" in f.message.lower() for f in report.findings))

    def test_swebench_evaluation_dir_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            inst = Path(tmp) / "model__x" / "inst__1"
            inst.mkdir(parents=True)
            (inst / "report.json").write_text(json.dumps({"inst__1": {"resolved": False}}))
            report = run_rl_gate(Path(tmp), adapter="swebench")
        self.assertEqual(report.sample_count, 1)

    def test_swebb001_rule_id_and_per_instance_source(self):
        report = run_rl_gate(FIXTURES / "swebench", adapter="swebench")
        swb = [f for f in report.findings if f.rule_id == "SWB001"]
        self.assertTrue(swb)
        self.assertTrue(len({f.source for f in swb}) >= 1)

    def test_cli_json_stdout_without_out(self):
        import io

        argv = [
            "honestenv",
            "rl-gate",
            str(FIXTURES / "harbor_nan"),
            "--adapter",
            "harbor",
            "--format",
            "json",
        ]
        buffer = io.StringIO()
        with patch.object(sys, "argv", argv), patch.object(sys, "stdout", buffer):
            code = cli.run()
        self.assertEqual(code, 1)
        payload = json.loads(buffer.getvalue())
        self.assertIn("findings", payload)

    def test_rl001_bool_reward(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "verifier").mkdir()
            (trial / "verifier" / "reward.json").write_text(json.dumps({"reward": True}))
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertTrue(any(f.rule_id == "RL001" and "Boolean" in f.message for f in report.findings))

    def test_rl002_skips_non_finite_kind_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp) / "t1"
            trial.mkdir()
            (trial / "verifier").mkdir()
            (trial / "verifier" / "reward.json").write_text(json.dumps({"reward": float("nan")}))
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            trial2 = Path(tmp) / "t2"
            trial2.mkdir()
            (trial2 / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t2", "verifier_result": {"rewards": {"reward": "x"}}})
            )
            report = run_rl_gate(Path(tmp), adapter="harbor")
        rl002 = [f for f in report.findings if f.rule_id == "RL002" and "Inconsistent reward value types" in f.message]
        self.assertEqual(rl002, [])


class RlGateRound2Tests(unittest.TestCase):
    def test_rl001_bool_in_result_json_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": True}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertTrue(any(f.rule_id == "RL001" for f in report.findings))

    def test_rl002_txt_json_numeric_equivalent(self):
        from honestenv.adapters.reward_values import verifier_txt_json_equivalent

        self.assertTrue(verifier_txt_json_equivalent("1", {"reward": 1.0}))
        self.assertTrue(verifier_txt_json_equivalent("0.0\n", {"reward": 0.0}))
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "verifier").mkdir()
            (trial / "verifier" / "reward.txt").write_text("1")
            (trial / "verifier" / "reward.json").write_text(json.dumps({"reward": 1.0}))
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertFalse(any(f.rule_id == "RL002" and "reward.txt" in f.message for f in report.findings))

    def test_rl006_message_tool_calls_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "agent").mkdir()
            (trial / "agent" / "trajectory.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "agent": {"name": "a"},
                        "steps": [
                            {
                                "source": "agent",
                                "message": {
                                    "tool_calls": [
                                        {"type": "function", "function": {"name": "x", "arguments": "{bad"}},
                                    ]
                                },
                            }
                        ],
                    }
                )
            )
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertTrue(any(f.rule_id == "RL006" and "OpenAI" in f.message for f in report.findings))

    def test_rl006_logprobs_non_finite(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "agent").mkdir()
            (trial / "agent" / "trajectory.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "agent": {"name": "a"},
                        "steps": [
                            {"source": "agent", "metrics": {"logprobs": [0.1, float("nan")]}},
                        ],
                    }
                )
            )
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertTrue(any(f.rule_id == "RL006" and "logprob" in f.message.lower() for f in report.findings))

    def test_rl008_trajectory_record_id_not_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "agent").mkdir()
            (trial / "agent" / "trajectory.atif.jsonl").write_text(
                json.dumps({"type": "meta", "meta": {"schema_version": "ATIF-v2.0"}})
                + "\n"
                + json.dumps({"type": "trajectory", "trajectory_id": "main-1#sub-aaa"})
                + "\n"
                + json.dumps(
                    {
                        "type": "step",
                        "step": {
                            "source": "agent",
                            "observation": {
                                "results": [
                                    {"subagent_trajectory_ref": [{"trajectory_id": "main-1#sub-aaa"}]}
                                ]
                            },
                        },
                    }
                )
                + "\n"
            )
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertFalse(any(f.rule_id == "RL008" and "subagent" in f.message.lower() for f in report.findings))

    def test_corrupt_jsonl_line_rlcorrupt(self):
        with tempfile.TemporaryDirectory() as tmp:
            trial = Path(tmp)
            (trial / "agent").mkdir()
            (trial / "agent" / "trajectory.atif.jsonl").write_text(
                json.dumps({"type": "meta", "meta": {"schema_version": "ATIF-v2.0"}}) + "\n{not json\n"
            )
            (trial / "result.json").write_text(
                json.dumps({"reward_valid": True, "task_name": "t", "verifier_result": {"rewards": {"reward": 1.0}}})
            )
            report = run_rl_gate(trial, adapter="harbor")
        self.assertTrue(any(f.rule_id == "RLCORRUPT" for f in report.findings))

    def test_swebench_conflicting_pytest_summaries(self):
        with tempfile.TemporaryDirectory() as tmp:
            inst = Path(tmp) / "model__x" / "inst__1"
            inst.mkdir(parents=True)
            (inst / "report.json").write_text(json.dumps({"inst__1": {"resolved": True}}))
            (inst / "test_output.txt").write_text(
                "=== 3 passed in 0.1s ===\n=== 1 failed, 2 passed in 0.2s ===\n"
            )
            report = run_rl_gate(Path(tmp), adapter="swebench")
        self.assertTrue(any(f.rule_id == "SWB001" and "pytest" in f.message.lower() for f in report.findings))