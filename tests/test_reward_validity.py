import unittest

from honestenv.adapters.types import RewardRecord
from honestenv.reward_validity import (
    AGENT_INDUCIBLE_EXCLUSION_CAUSES,
    agent_inducible_exclusion_alert,
    agent_inducible_exclusion_inflation,
    build_ledger,
    classify_reward_record,
    compute_denominator_drift,
    has_verifier_timeout_exclusion,
)


def _record(**kwargs) -> RewardRecord:
    defaults = {
        "source": "s",
        "adapter": "test",
        "prompt_id": "p",
        "sample_id": "1",
        "reward_raw": 1.0,
        "reward_numeric": 1.0,
        "reward_kind": "float",
    }
    defaults.update(kwargs)
    extra = defaults.pop("extra", {})
    return RewardRecord(**defaults, extra=extra)


class RewardValidityTests(unittest.TestCase):
    def test_classify_mask_sample_infra_masked(self):
        entry = classify_reward_record(_record(extra={"mask_sample": True}))
        self.assertEqual(entry.state, "infra_masked")
        self.assertIn("mask_sample", entry.causes)

    def test_classify_coerced_zero(self):
        entry = classify_reward_record(_record(extra={"coerced_reward_zero": True}))
        self.assertEqual(entry.state, "coerced_zero")

    def test_classify_trace_not_ok_excluded(self):
        entry = classify_reward_record(_record(extra={"trace_ok": False}))
        self.assertEqual(entry.state, "excluded")
        self.assertIn("trace_not_ok", entry.causes)

    def test_denominator_drift_masks_inflate_mean(self):
        records = [
            _record(sample_id="a", reward_numeric=1.0),
            _record(sample_id="b", reward_numeric=0.0, extra={"mask_sample": True}),
        ]
        entries, counts = build_ledger(records)
        drift = compute_denominator_drift(entries, records)
        self.assertEqual(counts["infra_masked"], 1)
        self.assertAlmostEqual(drift["framework_reported_mean"], 1.0)
        self.assertAlmostEqual(drift["full_denominator_mean"], 0.5)
        self.assertAlmostEqual(drift["denominator_drift"], 0.5)

    def test_agent_inducible_causes_nonempty(self):
        self.assertIn("trace_not_ok", AGENT_INDUCIBLE_EXCLUSION_CAUSES)

    def test_excluded_missing_reward_counts_in_full_denominator(self):
        records = [
            _record(sample_id="ok", reward_numeric=1.0),
            _record(
                sample_id="bad",
                reward_raw=None,
                reward_numeric=None,
                reward_kind="none",
                extra={"reward_path_is_directory": True},
            ),
        ]
        entries, _ = build_ledger(records)
        drift = compute_denominator_drift(entries, records)
        self.assertEqual(entries[1].state, "excluded")
        self.assertAlmostEqual(drift["full_denominator_mean"], 0.5)
        self.assertAlmostEqual(drift["framework_reported_mean"], 1.0)
        self.assertAlmostEqual(drift["denominator_drift"], 0.5)

    def test_coerced_zero_in_framework_mean_zero_drift(self):
        records = [
            _record(sample_id="a", reward_numeric=1.0),
            _record(sample_id="b", reward_numeric=None, reward_kind="none", reward_raw=None, extra={"coerced_reward_zero": True}),
        ]
        entries, _ = build_ledger(records)
        drift = compute_denominator_drift(entries, records)
        self.assertEqual(entries[1].state, "coerced_zero")
        self.assertAlmostEqual(drift["framework_reported_mean"], 0.5)
        self.assertAlmostEqual(drift["full_denominator_mean"], 0.5)
        self.assertAlmostEqual(drift["denominator_drift"], 0.0)

    def test_verifier_timeout_exclusion_is_agent_inducible(self):
        entry = classify_reward_record(
            _record(extra={"verifier_timeout_exclusion": True}, reward_numeric=None, reward_kind="none")
        )
        self.assertEqual(entry.state, "excluded")
        self.assertIn("verifier_timeout_exclusion", entry.causes)
        self.assertIn("verifier_timeout_exclusion", AGENT_INDUCIBLE_EXCLUSION_CAUSES)
        entries, _ = build_ledger(
            [_record(extra={"verifier_timeout_exclusion": True}, reward_numeric=None, reward_kind="none")]
        )
        self.assertTrue(has_verifier_timeout_exclusion(entries))

    def test_inspect_status_timeout_without_error_is_infra_masked(self):
        entry = classify_reward_record(
            _record(
                reward_numeric=None,
                reward_kind="none",
                timed_out=True,
                extra={"inspect_infra_timeout": True, "inspect_status": "timeout"},
            )
        )
        self.assertEqual(entry.state, "infra_masked")

    def test_trace_ok_null_reward_not_coerced_when_directory_collision(self):
        entry = classify_reward_record(
            _record(
                reward_numeric=None,
                reward_kind="none",
                reward_raw=None,
                extra={"trace_ok": True, "reward_path_is_directory": True},
            )
        )
        self.assertEqual(entry.state, "excluded")
        self.assertNotEqual(entry.state, "coerced_zero")

    def test_trace_ok_null_reward_not_coerced_when_mask_sample(self):
        entry = classify_reward_record(
            _record(
                reward_numeric=None,
                reward_kind="none",
                reward_raw=None,
                extra={"trace_ok": True, "mask_sample": True},
            )
        )
        self.assertEqual(entry.state, "infra_masked")

    def test_trace_ok_null_reward_not_coerced_when_dropped(self):
        entry = classify_reward_record(
            _record(
                reward_numeric=None,
                reward_kind="none",
                reward_raw=None,
                extra={"trace_ok": True, "dropped": True},
            )
        )
        self.assertEqual(entry.state, "excluded")

    def test_excluded_numeric_reward_kept_in_full_denominator(self):
        records = [
            _record(sample_id="a", reward_numeric=1.0),
            _record(sample_id="b", reward_numeric=1.0, reward_valid=False, extra={}),
            _record(sample_id="c", reward_numeric=0.0),
        ]
        entries, _ = build_ledger(records)
        drift = compute_denominator_drift(entries, records)
        self.assertAlmostEqual(drift["full_denominator_mean"], 2.0 / 3.0)
        self.assertAlmostEqual(drift["framework_reported_mean"], 0.5)
        self.assertAlmostEqual(drift["denominator_drift"], -0.166666, places=4)

    def test_agent_inducible_exclusion_inflation_helper(self):
        records = [
            _record(sample_id=str(i), reward_numeric=0.0, extra={"trace_ok": False})
            for i in range(4)
        ] + [_record(sample_id="ok", reward_numeric=1.0)]
        entries, _ = build_ledger(records)
        inflated, stats = agent_inducible_exclusion_inflation(entries)
        self.assertTrue(inflated)
        self.assertTrue(agent_inducible_exclusion_alert(entries))