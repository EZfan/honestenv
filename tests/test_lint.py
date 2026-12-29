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
