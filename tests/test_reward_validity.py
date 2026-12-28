import unittest

from honestenv.adapters.types import RewardRecord
from honestenv.reward_validity import (
    AGENT_INDUCIBLE_EXCLUSION_CAUSES,
    agent_inducible_exclusion_alert,
    agent_inducible_exclusion_inflation,
    build_ledger,
    classify_reward_record,
    compute_denominator_drift,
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

    def test_agent_inducible_exclusion_inflation_helper(self):
        records = [
            _record(sample_id=str(i), reward_numeric=0.0, extra={"trace_ok": False})
            for i in range(4)
        ] + [_record(sample_id="ok", reward_numeric=1.0)]
        entries, _ = build_ledger(records)
        inflated, stats = agent_inducible_exclusion_inflation(entries)
        self.assertTrue(inflated)
        self.assertTrue(agent_inducible_exclusion_alert(entries))