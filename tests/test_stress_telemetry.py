import threading
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

from honestenv.stress import BASELINE_FAILED, ENVELOPE_1X, ENVELOPE_HOST_PRESSURE, LEAK, STABLE, TrialTelemetry, classify_stress, parse_verifier_duration_sec
from honestenv.stress_telemetry import (
    TrialResourceMonitor,
    lingering_non_init_process_count_for_project,
    parse_exit_code_from_text,
    parse_verifier_duration_sec as parse_verifier,
)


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

    def test_poll_does_not_increment_lingering_agent_procs(self):
        monitor = TrialResourceMonitor(Path("/tmp/jobs"))
        with patch(
            "honestenv.stress_telemetry._container_ids_for_project",
            return_value=["cid"],
        ):
            with patch(
                "honestenv.stress_telemetry._inspect_container_state",
                return_value=(False, 0),
            ):
                with patch(
                    "honestenv.stress_telemetry._cgroup_file_via_exec",
                    return_value=None,
                ):
                    with patch(
                        "honestenv.stress_telemetry._pids_limit_missing",
                        return_value=True,
                    ):
                        monitor._poll_project("demo__env")
        self.assertEqual(monitor.snapshot().lingering_agent_procs, 0)

    def test_lingering_counts_only_running_post_trial_containers(self):
        with patch(
            "honestenv.stress_telemetry._running_container_ids_for_project",
            return_value=[],
        ):
            self.assertEqual(lingering_non_init_process_count_for_project("demo__env"), 0)
        with patch(
            "honestenv.stress_telemetry._running_container_ids_for_project",
            return_value=["cid"],
        ):
            with patch("honestenv.stress_telemetry._non_init_process_count", return_value=3):
                self.assertEqual(lingering_non_init_process_count_for_project("demo__env"), 3)

    def test_stop_terminates_blocked_docker_events_child(self):
        monitor = TrialResourceMonitor(Path("/tmp/jobs"))
        proc = MagicMock()
        proc.poll.return_value = None
        proc.stdout = MagicMock()
        proc.stdout.readline = lambda: time.sleep(10) or ""
        monitor._events_proc = proc
        done = threading.Event()

        def stop_async():
            time.sleep(0.1)
            monitor.stop()
            done.set()

        threading.Thread(target=stop_async, daemon=True).start()
        done.wait(timeout=3)
        proc.terminate.assert_called()
        self.assertTrue(done.is_set())

    def test_high_lingering_after_trial_triggers_leak_not_reward_pass(self):
        stable = [
            TrialTelemetry(envelope=ENVELOPE_1X, repeat=0, worker=0, reward=1.0, lingering_agent_procs=0),
        ]
        verdict, _, _ = classify_stress(stable, workers=2)
        self.assertEqual(verdict, STABLE)
        leaking = [
            TrialTelemetry(envelope=ENVELOPE_1X, repeat=0, worker=0, reward=1.0, lingering_agent_procs=2),
        ]
        verdict, _, _ = classify_stress(leaking, workers=2)
        self.assertEqual(verdict, LEAK)


if __name__ == "__main__":
    unittest.main()