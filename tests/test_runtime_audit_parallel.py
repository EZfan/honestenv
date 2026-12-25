import contextlib
import io
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv import cli
FIXTURES = Path(__file__).parent / "fixtures" / "runtime_audit"


class RuntimeAuditParallelTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.dataset = self.root / "tasks"
        self.dataset.mkdir()
        for name in ("partial-reward", "weak-existence"):
            source = FIXTURES / name
            if source.is_dir():
                import shutil
                shutil.copytree(source, self.dataset / name)
        self.state = self.root / "state.json"
        self.commands = []
        self.trials = []
        self.concurrent = 0
        self.peak = 0
        self.gate = None
        self.responses = iter(())

    def command(self, argv, **options):
        self.commands.append(list(argv))
        program, action, *_ = argv
        if (program, action) == ("harbor", "run"):
            self.concurrent += 1
            self.peak = max(self.peak, self.concurrent)
            task = Path(argv[argv.index("-p") + 1]).name
            if self.gate is not None and task in ("partial-reward", "task-a"):
                self.gate.acquire(timeout=30)
            time.sleep(0.05)
            jobs = Path(argv[argv.index("--jobs-dir") + 1])
            trial = jobs / "job" / "trial"
            trial.mkdir(parents=True, exist_ok=True)
            verifier = trial / "verifier"
            verifier.mkdir(parents=True, exist_ok=True)
            response = next(self.responses, {})
            if response.get("hang"):
                time.sleep(60)
            reward = response.get("reward", 0)
            if reward is not None:
                (verifier / "reward.txt").write_text(f"{reward}\n")
            (trial / "result.json").write_text(json.dumps({
                "reward_valid": True,
                "verifier_result": {"rewards": {"reward": reward}} if reward is not None else {},
            }))
            (trial / "lock.json").write_text('{"digest": "fixture-digest"}')
            (trial / "trial.log").write_text("")
            self.concurrent -= 1
            return subprocess.CompletedProcess(argv, 0, "", "")

        if program == "docker" and action == "ps" and "-aq" in argv:
            return subprocess.CompletedProcess(argv, 0, "", "")
        if program == "docker" and action in ("version", "--version"):
            return subprocess.CompletedProcess(argv, 0, "26.1.5\n", "")
        if program == "harbor" and action in ("version", "--version"):
            return subprocess.CompletedProcess(argv, 0, "harbor 0.31.0\n", "")
        if program == "docker" and action == "run":
            return subprocess.CompletedProcess(argv, 0, "", "")
        if program == "docker" and action == "network":
            return subprocess.CompletedProcess(argv, 0, "net\n", "")
        return subprocess.CompletedProcess(argv, 0, "", "")

    def run_with_timeout(self, argv, timeout, process_slot=None, grace=5.0, cwd=None):
        try:
            result = self.command(list(argv), timeout=timeout, cwd=cwd)
            if process_slot is not None:
                process_slot["proc"] = None
            return result, None
        except subprocess.TimeoutExpired as error:
            if process_slot is not None:
                process_slot["proc"] = None
            return None, error

    def run_cli(self, *flags, task=None):
        args = ["honestenv", "audit", str(task or self.dataset), "--profile", "audit", "--tier", "docker",
                "--out", str(self.state)]
        stderr = io.StringIO()
        with (
            patch.object(sys, "argv", args + list(flags)),
            patch("subprocess.run", side_effect=self.command),
            patch("honestenv.runtime_audit.run_with_timeout", side_effect=self.run_with_timeout),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(stderr),
        ):
            code = cli.run()
        self.last_stderr = stderr.getvalue()
        return code

    def read_state(self):
        return json.loads(self.state.read_text())

    @staticmethod
    def _stable_results(results):
        cleaned = {}
        for key, row in results.items():
            row = dict(row)
            for field in ("started_at", "finished_at", "elapsed_s"):
                row.pop(field, None)
            cleaned[key] = row
        return cleaned

    def test_workers_run_tasks_concurrently(self):
        import shutil
        for child in list(self.dataset.iterdir()):
            shutil.rmtree(child)
        for name in ("task-a", "task-b"):
            shutil.copytree(FIXTURES / "partial-reward", self.dataset / name)
        self.gate = threading.Semaphore(0)
        threading.Timer(0.15, self.gate.release).start()
        self.assertEqual(self.run_cli("--workers", "2", "--timeout", "5", "--no-oracle"), 0)
        self.assertGreaterEqual(self.peak, 2)
        names = list(self.read_state()["verdicts"])
        self.assertEqual(names, sorted(names))

    def test_summary_md_task_rows_sorted_with_workers(self):
        import shutil
        for child in list(self.dataset.iterdir()):
            shutil.rmtree(child)
        for name in ("task-z", "task-a"):
            shutil.copytree(FIXTURES / "partial-reward", self.dataset / name)
        summary = self.root / "summary.md"
        self.assertEqual(
            self.run_cli("--workers", "2", "--summary-md", str(summary), "--no-oracle"),
            0,
        )
        text = summary.read_text()
        self.assertLess(text.index("| task-a |"), text.index("| task-z |"))

    def test_deterministic_results_with_workers(self):
        self.run_cli("--workers", "1", "--no-oracle")
        one = self.read_state()
        self.state.unlink()
        self.peak = 0
        self.concurrent = 0
        self.run_cli("--workers", "2", "--no-oracle")
        two = self.read_state()
        self.assertEqual(sorted(one["results"]), sorted(two["results"]))
        self.assertEqual(self._stable_results(one["results"]), self._stable_results(two["results"]))

    def test_task_timeout_marks_task_and_allows_others(self):
        base = self.run_with_timeout

        def fake(argv, timeout, process_slot=None, **kwargs):
            if "partial-reward" in argv[argv.index("-p") + 1]:
                return None, subprocess.TimeoutExpired(argv, timeout)
            return base(argv, timeout, process_slot=process_slot, **kwargs)

        self.run_with_timeout = fake
        try:
            code = self.run_cli("--workers", "2", "--task-timeout-sec", "1", "--timeout", "30", "--no-oracle")
        finally:
            self.run_with_timeout = base
        state = self.read_state()
        self.assertEqual(code, 1)
        self.assertFalse(state["complete"])
        self.assertEqual(state["verdicts"].get("partial-reward"), "timeout")
        self.assertIn("weak-existence:nop", state["results"])

    def test_invalid_workers_and_task_timeout_exit_two(self):
        for flags in (("--workers", "0"), ("--task-timeout-sec", "0")):
            with self.subTest(flags=flags):
                self.assertEqual(self.run_cli(*flags), 2)

    @patch("honestenv.runtime_audit.cleanup_trial_resources", return_value=(True, ""))
    def test_trial_invokes_container_cleanup(self, cleanup):
        self.run_cli(task=self.dataset / "partial-reward")
        self.assertTrue(cleanup.called)
        jobs_dir = cleanup.call_args.args[0]
        self.assertTrue(str(jobs_dir).endswith("/jobs"))


if __name__ == "__main__":
    unittest.main()