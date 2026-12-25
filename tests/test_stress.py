import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv import cli
from honestenv.stress import (
    BASELINE_FAILED,
    ENVELOPE_1X,
    ENVELOPE_3X,
    ENVELOPE_HOST_PRESSURE,
    HARNESS_CONFLICT,
    LEAK,
    LOAD_SENSITIVE,
    RESOURCE_SENSITIVE,
    STABLE,
    TrialTelemetry,
    _apply_monitor_snapshot,
    _parse_exception_fields,
    annotate_oom_fields,
    build_stress_plan,
    classify_stress,
    detect_harness_conflict,
    parse_envelopes,
    run_stress,
    stress_exit_code,
)
from honestenv.stress_telemetry import TrialResourceMonitor


class FakeStressRunner:
    def __init__(self, factory):
        self.factory = factory

    def run(self, package, *, envelope, repeat, worker, multiplier, workers):
        return self.factory(envelope=envelope, repeat=repeat, worker=worker)


def telemetry(**kwargs) -> TrialTelemetry:
    base = dict(
        envelope=ENVELOPE_1X,
        repeat=0,
        worker=0,
        reward=1.0,
    )
    base.update(kwargs)
    return TrialTelemetry(**base)


class StressClassificationTests(unittest.TestCase):
    def test_exit_137_without_oom_is_sigkill_unconfirmed(self):
        trial = telemetry(reward=0.0, exit_code=137, oom_killed=False, cgroup_oom_kill_delta=0)
        annotate_oom_fields(trial)
        self.assertTrue(trial.sigkill_unconfirmed_oom)
        self.assertFalse(trial.verified_oom())

    def test_exception_dict_exited_with_code_preserved_over_teardown_137(self):
        _, message, code = _parse_exception_fields(
            {"exception_message": "Oracle solution exited with code 2"}
        )
        self.assertEqual(code, 2)
        trial = telemetry(reward=0.0, exit_code=code, exception_message=message)
        monitor = TrialResourceMonitor(Path("/tmp/jobs"))
        monitor.snapshot().exit_code = 137
        _apply_monitor_snapshot(trial, monitor)
        self.assertEqual(trial.exit_code, 2)

    def test_reward_pass_teardown_137_clears_sigkill_flag(self):
        trial = telemetry(reward=1.0, exit_code=137)
        annotate_oom_fields(trial)
        self.assertIsNone(trial.exit_code)
        self.assertFalse(trial.sigkill_unconfirmed_oom)

    def test_exit_137_with_oom_killed_is_verified_oom(self):
        trial = telemetry(reward=0.0, exit_code=137, oom_killed=True)
        annotate_oom_fields(trial)
        self.assertFalse(trial.sigkill_unconfirmed_oom)
        self.assertTrue(trial.verified_oom())

    def test_cgroup_delta_proves_oom(self):
        trial = telemetry(reward=0.0, exit_code=137, cgroup_oom_kill_delta=2)
        annotate_oom_fields(trial)
        self.assertTrue(trial.verified_oom())
        self.assertFalse(trial.sigkill_unconfirmed_oom)

    def test_resource_sensitive_when_1x_oom_and_3x_pass(self):
        trials = [
            telemetry(envelope=ENVELOPE_1X, reward=0.0, oom_killed=True),
            telemetry(envelope=ENVELOPE_3X, reward=1.0),
        ]
        verdict, reasons, _ = classify_stress(trials, workers=2)
        self.assertEqual(verdict, RESOURCE_SENSITIVE)
        self.assertTrue(reasons)

    def test_harness_conflict_message(self):
        self.assertTrue(detect_harness_conflict("Error: container name already in use"))
        self.assertTrue(detect_harness_conflict("Bind failed: port is already allocated"))
        trial = telemetry(
            envelope=ENVELOPE_HOST_PRESSURE,
            reward=None,
            exception_message="port is already allocated",
            harness_conflict=True,
        )
        verdict, _, _ = classify_stress([trial], workers=2)
        self.assertEqual(verdict, HARNESS_CONFLICT)

    def test_leak_detection(self):
        trial = telemetry(leaked_containers=["abc"], reward=1.0)
        verdict, _, _ = classify_stress([trial], workers=1)
        self.assertEqual(verdict, LEAK)

    def test_1x_failure_is_baseline_failed_not_load_sensitive(self):
        trials = [telemetry(envelope=ENVELOPE_1X, reward=0.0, exception_message="dns failure")]
        verdict, _, _ = classify_stress(trials, workers=2)
        self.assertEqual(verdict, BASELINE_FAILED)

    def test_load_sensitive_host_pressure(self):
        trials = [
            telemetry(envelope=ENVELOPE_1X, reward=1.0),
            telemetry(
                envelope=ENVELOPE_HOST_PRESSURE,
                reward=0.0,
                verifier_timeout_ratio=0.85,
                worker=0,
            ),
            telemetry(envelope=ENVELOPE_HOST_PRESSURE, reward=1.0, worker=1),
        ]
        verdict, _, _ = classify_stress(trials, workers=2)
        self.assertEqual(verdict, LOAD_SENSITIVE)

    def test_stable_all_pass(self):
        trials = [
            telemetry(envelope=ENVELOPE_1X, reward=1.0),
            telemetry(envelope=ENVELOPE_3X, reward=1.0),
            telemetry(envelope=ENVELOPE_HOST_PRESSURE, reward=1.0),
        ]
        verdict, _, _ = classify_stress(trials, workers=2)
        self.assertEqual(verdict, STABLE)
        from honestenv.stress import StressReport

        self.assertEqual(
            stress_exit_code(
                StressReport(
                    task_path="t",
                    envelopes=[ENVELOPE_1X],
                    repeats=1,
                    workers=1,
                    verdict=STABLE,
                )
            ),
            0,
        )


class HarborStressRunnerTests(unittest.TestCase):
    def test_timeout_still_runs_leak_inventory(self):
        from honestenv.stress import HarborStressRunner
        from honestenv.package import load
        from unittest.mock import MagicMock, patch
        from honestenv.stress_telemetry import TrialMonitorSnapshot

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "task"
        root.mkdir()
        (root / "task.toml").write_text('schema_version = "1.4"\n', encoding="utf-8")
        (root / "instruction.md").write_text("x\n", encoding="utf-8")
        (root / "solution").mkdir()
        (root / "solution/solve.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        (root / "tests").mkdir()
        (root / "tests/test.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        package = load(root)

        class FakeCompleted:
            returncode = 0
            stdout = ""
            stderr = ""

        with patch("honestenv.stress.run_with_timeout", return_value=(None, "timeout")):
            with patch("honestenv.stress.trial_names_in_jobs", return_value=["task__demo"]):
                with patch(
                    "honestenv.stress.list_compose_project_resources",
                    return_value=({"leaked"}, set(), set(), None),
                ):
                    with patch("honestenv.stress.TrialResourceMonitor") as monitor_cls:
                        monitor = MagicMock()
                        monitor.snapshot.return_value = TrialMonitorSnapshot()
                        monitor_cls.return_value = monitor
                        telemetry = HarborStressRunner(timeout_sec=1).run(
                            package,
                            envelope=ENVELOPE_1X,
                            repeat=0,
                            worker=0,
                            multiplier=1.0,
                            workers=1,
                        )
        self.assertEqual(telemetry.exception_type, "timeout")
        self.assertEqual(telemetry.leaked_containers, ["leaked"])


class StressRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "task"
        self.root.mkdir()
        (self.root / "task.toml").write_text(
            'schema_version = "1.4"\n[verifier]\ntimeout_sec = 30.0\n[environment]\nmemory_mb = 512\ncpus = 1\n',
            encoding="utf-8",
        )
        (self.root / "instruction.md").write_text("task\n", encoding="utf-8")
        (self.root / "solution").mkdir()
        (self.root / "solution/solve.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        (self.root / "tests").mkdir()
        (self.root / "tests/test.sh").write_text("#!/bin/sh\n", encoding="utf-8")

    def test_run_stress_with_fake_runner_exit_codes(self):
        def factory(**kwargs):
            if kwargs["envelope"] == ENVELOPE_1X:
                return telemetry(envelope=ENVELOPE_1X, reward=1.0)
            return telemetry(envelope=kwargs["envelope"], reward=1.0)

        report = run_stress(
            self.root,
            envelopes=[ENVELOPE_1X, ENVELOPE_3X],
            repeats=1,
            workers=1,
            runner=FakeStressRunner(factory),
        )
        self.assertEqual(report.verdict, STABLE)
        self.assertEqual(report.exit_code(), 0)

    def test_build_stress_plan_dry_run_fields(self):
        plan = build_stress_plan(self.root, envelopes=[ENVELOPE_1X], repeats=2, workers=2)
        self.assertEqual(plan["trial_count"], 2)
        self.assertEqual(plan["envelopes"], [ENVELOPE_1X])


class StressCLITests(unittest.TestCase):
    def run_cli(self, *args):
        with patch("sys.argv", ["honestenv", *map(str, args)]):
            with self.assertRaises(SystemExit) as exited:
                cli.main()
            return exited.exception.code

    def test_cli_invalid_envelopes_exit_2(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: None)
        code = self.run_cli("stress", root, "--envelopes", "bogus")
        self.assertEqual(code, 2)

    def test_cli_dry_run_exit_0(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "task"
        root.mkdir()
        (root / "task.toml").write_text('schema_version = "1.4"\n', encoding="utf-8")
        (root / "instruction.md").write_text("x\n", encoding="utf-8")
        code = self.run_cli("stress", root, "--dry-run", "--format", "json")
        self.assertEqual(code, 0)

    def test_cli_stable_vs_unstable_exit_codes(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "task"
        root.mkdir()
        (root / "task.toml").write_text('schema_version = "1.4"\n', encoding="utf-8")
        (root / "instruction.md").write_text("x\n", encoding="utf-8")
        (root / "solution").mkdir()
        (root / "solution/solve.sh").write_text("#!/bin/sh\n", encoding="utf-8")
        (root / "tests").mkdir()
        (root / "tests/test.sh").write_text("#!/bin/sh\n", encoding="utf-8")

        def stable(**kwargs):
            return telemetry(envelope=kwargs["envelope"], reward=1.0)

        with patch("honestenv.stress.run_stress") as run:
            from honestenv.stress import StressReport

            run.return_value = StressReport(
                task_path=str(root),
                envelopes=[ENVELOPE_1X],
                repeats=1,
                workers=1,
                verdict=STABLE,
            )
            self.assertEqual(self.run_cli("stress", root), 0)
            run.return_value.verdict = LOAD_SENSITIVE
            self.assertEqual(self.run_cli("stress", root), 1)

    def test_parse_envelopes_subset(self):
        self.assertEqual(parse_envelopes("1x,3x"), [ENVELOPE_1X, ENVELOPE_3X])


if __name__ == "__main__":
    unittest.main()