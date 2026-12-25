import unittest
from datetime import datetime, timezone
from pathlib import Path

from honestenv.stress import BASELINE_FAILED, ENVELOPE_1X, ENVELOPE_HOST_PRESSURE, classify_stress, parse_verifier_duration_sec
from honestenv.stress_telemetry import TrialResourceMonitor, parse_exit_code_from_text, parse_verifier_duration_sec as parse_verifier


class StressTelemetryTests(unittest.TestCase):
    def test_parse_exit_code_exited_with_code(self):
        self.assertEqual(parse_exit_code_from_text("process exited with code 137"), 137)
        self.assertEqual(parse_exit_code_from_text("Command exited with code 42"), 42)

    def test_verifier_duration_from_started_finished(self):
        started = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
        finished = datetime(2026, 1, 1, 0, 0, 58, 200000, tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
        duration = parse_verifier(
            {
                "verifier_result": {
                    "started_at": started,
                    "finished_at": finished,
                }
            }
        )
        self.assertAlmostEqual(duration or 0, 58.2, places=1)

    def test_stress_module_delegates_verifier_parser(self):
        started = "2026-01-01T00:00:00Z"
        finished = "2026-01-01T00:01:00Z"
        self.assertEqual(parse_verifier_duration_sec({"verifier": {"started_at": started, "finished_at": finished}}), 60.0)

    def test_baseline_failed_not_load_sensitive(self):
        from honestenv.stress import LOAD_SENSITIVE, TrialTelemetry

        trials = [
            TrialTelemetry(envelope=ENVELOPE_1X, repeat=0, worker=0, reward=0.0, exception_message="pypi dns fail"),
        ]
        verdict, _, _ = classify_stress(trials, workers=2)
        self.assertEqual(verdict, BASELINE_FAILED)
        self.assertNotEqual(verdict, LOAD_SENSITIVE)

    def test_monitor_snapshot_defaults(self):
        monitor = TrialResourceMonitor(Path("/tmp/nonexistent-jobs"))
        snap = monitor.snapshot()
        self.assertEqual(snap.lingering_agent_procs, 0)


if __name__ == "__main__":
    unittest.main()