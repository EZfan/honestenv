import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv import CommandResult, GateReport, TaskPackage, harbor_cli
from honestenv.gates.lint import check_lint


class HarborLintTest(unittest.TestCase):
    def setUp(self):
        harbor_cli.clear_lint_cache()

    @patch("honestenv.harbor_cli.subprocess.run")
    def test_lint_with_and_without_extended_selection(self, run):
        task_dir = Path("task directory")
        for options, argv, returncode in (
            ({}, ["harbor", "lint", "--extend-select", "ALL", str(task_dir)], 0),
            ({"extend_select_all": False}, ["harbor", "lint", str(task_dir)], 1),
        ):
            with self.subTest(options=options):
                run.return_value = subprocess.CompletedProcess(
                    argv, returncode, stdout="output", stderr="diagnostics"
                )
                self.assertEqual(
                    harbor_cli.lint(task_dir, **options),
                    CommandResult(argv, returncode, "output", "diagnostics"),
                )
                run.assert_called_with(argv, capture_output=True, text=True, check=False)

    @patch("honestenv.harbor_cli.subprocess.run")
    def test_lint_reuses_cache_for_same_task_metadata(self, run):
        import shutil
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "task"
            shutil.copytree(Path("tasks/reservation-window"), root)
            run.return_value = subprocess.CompletedProcess([], 0, stdout="", stderr="")
            harbor_cli.lint(root, extend_select_all=True)
            harbor_cli.lint(root, extend_select_all=True)
            (root / "tests" / "test.sh").write_text("#!/bin/sh\necho changed\n")
            harbor_cli.lint(root, extend_select_all=True)
            config = root / "task.toml"
            config.write_text(config.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            harbor_cli.lint(root, extend_select_all=True)
        self.assertEqual(run.call_count, 2)

    @patch("honestenv.harbor_cli.subprocess.run", side_effect=FileNotFoundError("harbor"))
    def test_missing_harbor_executable_is_actionable_not_a_crash(self, run):
        for result in (
            harbor_cli.lint(Path("task")),
            harbor_cli.run(Path("task"), agent="oracle"),
        ):
            self.assertEqual(result.returncode, 127)
            self.assertIn("harbor executable not found on PATH", result.stderr)
            self.assertIn("pip install honestenv", result.stderr)
        # A missing executable must not be cached as a lint verdict.
        run.side_effect = None
        run.return_value = subprocess.CompletedProcess([], 0, stdout="clean", stderr="")
        self.assertEqual(harbor_cli.lint(Path("task")).returncode, 0)

    def test_harbor_executable_falls_back_to_interpreter_sibling(self):
        import sys
        import tempfile

        with tempfile.TemporaryDirectory() as directory:
            sibling = Path(directory) / "harbor"
            sibling.write_text("#!/bin/sh\n", encoding="utf-8")
            with patch("honestenv.harbor_cli.shutil.which", return_value=None), \
                    patch.object(sys, "executable", str(Path(directory) / "python")):
                self.assertEqual(harbor_cli.harbor_executable(), str(sibling))
            sibling.unlink()
            with patch("honestenv.harbor_cli.shutil.which", return_value=None), \
                    patch.object(sys, "executable", str(Path(directory) / "python")):
                self.assertEqual(harbor_cli.harbor_executable(), "harbor")
        with patch("honestenv.harbor_cli.shutil.which", return_value="/usr/bin/harbor"):
            self.assertEqual(harbor_cli.harbor_executable(), "harbor")

    @patch("honestenv.gates.lint.harbor_cli.lint")
    def test_gate_fills_empty_lint_details(self, lint):
        package = TaskPackage(root=Path("task"), content_hash="hash")
        lint.return_value = CommandResult([], 0, "", "")
        self.assertEqual(check_lint(package).details, "harbor lint clean")
        lint.return_value = CommandResult([], 3, "", "  \n")
        self.assertEqual(
            check_lint(package).details,
            "harbor lint exited with status 3 and no output",
        )

    @patch("honestenv.gates.lint.harbor_cli.lint")
    def test_gate_maps_returncode_and_details(self, lint):
        package = TaskPackage(root=Path("task directory"), content_hash="hash")
        for returncode, stdout, stderr, passed, details in (
            (0, "clean", "", True, "clean"),
            (1, "output", "diagnostics", False, "diagnostics"),
            (2, "findings", "", False, "findings"),
        ):
            with self.subTest(returncode=returncode):
                lint.return_value = CommandResult([], returncode, stdout, stderr)
                self.assertEqual(check_lint(package), GateReport("lint", passed, details))
                lint.assert_called_with(package.root)


class HarborSiblingEverywhereTest(unittest.TestCase):
    """Every harbor invocation honestenv makes uses harbor_executable().

    #143 fixed the lint/runtime gates in harbor_cli; evidence, runtime
    audit, and stress still called bare "harbor", so they failed on
    installs where harbor is only beside the interpreter.
    """

    SIBLING = "/opt/venv/bin/harbor"

    def _task(self, root):
        task = root / "task"
        task.mkdir(parents=True)
        (task / "task.toml").write_text('version = "1"\n', encoding="utf-8")
        (task / "instruction.md").write_text("x\n", encoding="utf-8")
        return task

    def test_evidence_replay_uses_resolved_harbor(self):
        import json
        import tempfile

        from honestenv import evidence
        from honestenv.package import load

        with tempfile.TemporaryDirectory() as directory:
            pack = Path(directory) / "pack"
            task = self._task(pack)
            (pack / "replay.json").write_text(
                json.dumps(
                    {"version": 1, "agent": "oracle", "task_hash": load(task).content_hash}
                ),
                encoding="utf-8",
            )
            with patch(
                "honestenv.evidence.harbor_executable", return_value=self.SIBLING
            ), patch("honestenv.evidence.subprocess.run") as run:
                run.return_value = subprocess.CompletedProcess([], 0)
                self.assertEqual(evidence.replay(pack), 1)  # no reward recorded
            self.assertEqual(run.call_args.args[0][:2], [self.SIBLING, "run"])

    def test_runtime_trial_uses_resolved_harbor(self):
        import tempfile

        from honestenv import runtime_audit
        from honestenv.package import load

        with tempfile.TemporaryDirectory() as directory:
            package = load(self._task(Path(directory)))
            commands = []

            def fake_run(command, **kwargs):
                commands.append(command)
                return None, "timeout"

            with patch.object(
                runtime_audit.harbor_cli, "harbor_executable", return_value=self.SIBLING
            ), patch.object(runtime_audit, "run_with_timeout", side_effect=fake_run):
                row = runtime_audit._trial(
                    package,
                    "oracle",
                    None,
                    1,
                    {"effective_network": "default"},
                    None,
                    cleanup_containers=False,
                )
            self.assertEqual(row["classification"], "timeout")
            self.assertEqual(commands[0][:2], [self.SIBLING, "run"])

    def test_stress_trial_uses_resolved_harbor(self):
        import tempfile
        from unittest.mock import MagicMock

        from honestenv.package import load
        from honestenv.stress import ENVELOPE_1X, HarborStressRunner
        from honestenv.stress_telemetry import TrialMonitorSnapshot

        with tempfile.TemporaryDirectory() as directory:
            package = load(self._task(Path(directory)))
            commands = []

            def fake_run(command, **kwargs):
                commands.append(command)
                return None, "timeout"

            with patch(
                "honestenv.stress.harbor_executable", return_value=self.SIBLING
            ), patch(
                "honestenv.stress.run_with_timeout", side_effect=fake_run
            ), patch(
                "honestenv.stress.TrialResourceMonitor"
            ) as monitor_cls:
                monitor_cls.return_value.snapshot.return_value = TrialMonitorSnapshot()
                telemetry = HarborStressRunner(timeout_sec=1).run(
                    package,
                    envelope=ENVELOPE_1X,
                    repeat=0,
                    worker=0,
                    multiplier=1.0,
                    workers=1,
                )
            self.assertEqual(telemetry.exception_type, "timeout")
            self.assertEqual(commands[0][:2], [self.SIBLING, "run"])
