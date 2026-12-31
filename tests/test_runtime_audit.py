import contextlib
import io
import itertools
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from honestenv import cli
from honestenv.runner import audit_static_gate_count
from honestenv.runtime_audit import _best_effort_cleanup_process_slot, _planned_runtime_cases


FIXTURES = Path(__file__).parent / "fixtures" / "runtime_audit"
RUN = subprocess.run


class RuntimeAuditTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.dataset = self.root / "tasks"
        shutil.copytree(FIXTURES, self.dataset)
        self.task = self.dataset / "partial-reward"
        self.state = self.root / "state.json"
        self.evidence = self.root / "evidence"
        self.trials = []
        self.commands = []
        self.unavailable = None
        self.bridge_works = True
        self.responses = iter(())
        self._last_harbor_response = {}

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

    def run_cli(self, *flags, task=None, runtime=True):
        args = ["honestenv", "audit", str(task or self.task), "--out", str(self.state)]
        if runtime:
            args.extend(["--profile", "audit", "--tier", "docker"])
        with (
            patch.object(sys, "argv", args + list(flags)),
            patch("subprocess.run", side_effect=self.command),
            patch("honestenv.runtime_audit.run_with_timeout", side_effect=self.run_with_timeout),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            return cli.run()

    def command(self, argv, **options):
        self.commands.append(list(argv))
        program = Path(argv[0]).name
        action = argv[1] if len(argv) > 1 else ""
        if program == self.unavailable:
            raise FileNotFoundError(program)
        output = ""
        code = 0
        if (program, action) == ("harbor", "run"):
            task = Path(argv[argv.index("-p") + 1])
            agent = argv[argv.index("-a") + 1]
            jobs = Path(argv[argv.index("--jobs-dir") + 1])
            trial = jobs / "job" / "trial"
            solve = task / "solution" / "solve.sh"
            overlay = ""
            if "--extra-docker-compose" in argv:
                overlay = Path(argv[argv.index("--extra-docker-compose") + 1]).read_text()
            self.trials.append({
                "argv": argv,
                "task": task,
                "agent": agent,
                "solve": solve.read_text() if solve.exists() else "",
                "overlay": overlay,
                "timeout": options.get("timeout"),
            })
            try:
                response = next(self.responses)
                self._last_harbor_response = response
            except StopIteration:
                response = {}
            if response.get("timeout"):
                raise subprocess.TimeoutExpired(argv, options.get("timeout"))
            verifier = trial / "verifier"
            verifier.mkdir(parents=True)
            reference = self.dataset / "weak-existence" / "solution" / "solve.sh"
            reference_solution = reference.read_text() if reference.is_file() else None
            default_reward = int(
                agent == "oracle" and reference_solution is not None
                and self.trials[-1]["solve"] == reference_solution
            )
            reward = response.get("reward", default_reward)
            rewards = {"reward": reward} if reward is not None else {}
            result = {
                "reward_valid": response.get("valid", reward is not None),
                "verifier_result": {"rewards": rewards},
                "exception_info": response.get("exception"),
            }
            (trial / "result.json").write_text(json.dumps(result))
            (trial / "lock.json").write_text('{"digest": "fixture-digest"}')
            (trial / "trial.log").write_text(response.get("trial_log", ""))
            if "oracle_log" in response:
                (trial / "agent").mkdir()
                (trial / "agent/oracle.txt").write_text(response["oracle_log"])
            (verifier / "test-stdout.txt").write_text(response.get("verifier_log", ""))
            (verifier / "test-stderr.txt").write_text(response.get("verifier_stderr", ""))
            if reward is not None:
                (verifier / "reward.txt").write_text(f"{reward}\n")
            return subprocess.CompletedProcess(argv, response.get("code", 0), "", response.get("stderr", ""))

        if (program, action) == ("docker", "run"):
            code = int(not self.bridge_works and "host" not in argv)
        elif (program, action) == ("docker", "network") and "create" in argv:
            output = "fixture-network\n"
        elif program == "docker" and action in ("version", "--version", "info"):
            output = "26.1.5\n"
        elif program == "harbor" and action in ("version", "--version"):
            output = "harbor 0.31.0\n"
        return subprocess.CompletedProcess(argv, code, output, "")

    def read_state(self):
        return json.loads(self.state.read_text())

    def result(self, case="nop", task=None):
        return self.read_state()["results"][f"{(task or self.task).name}:{case}"]

    def test_default_network_and_runtime_timeout(self):
        self.bridge_works = False
        self.assertEqual(self.run_cli(), 0)
        result = self.result()
        self.assertEqual(result["classification"], "clean")
        self.assertEqual(result["reward"], 0)
        self.assertTrue(result["passed"])
        self.assertEqual(self.trials[0]["overlay"], "")
        self.assertGreaterEqual(self.trials[0]["timeout"], 290)
        self.assertLessEqual(self.trials[0]["timeout"], 300)
        self.assertTrue(self.read_state()["complete"])
        argv = self.trials[0]["argv"]
        self.assertEqual(argv[:3], ["harbor", "run", "-p"])
        self.assertEqual(argv[4:9], ["-a", "nop", "-e", "docker", "--jobs-dir"])
        self.assertIn("--yes", argv)

    def test_explicit_timeout_and_host_network(self):
        self.assertEqual(self.run_cli("--timeout", "25", "--runtime-network", "host"), 0)
        self.assertGreaterEqual(self.trials[0]["timeout"], 20)
        self.assertLessEqual(self.trials[0]["timeout"], 25)
        self.assertEqual(self.trials[0]["overlay"], "services:\n  main:\n    network_mode: host\n")

    def test_auto_network_checks_once_for_directory(self):
        self.bridge_works = False
        self.assertEqual(self.run_cli("--runtime-network", "auto", task=self.dataset), 0)
        creates = [argv for argv in self.commands if argv[:3] == ["docker", "network", "create"]]
        self.assertEqual(len(creates), 1)
        self.assertTrue(self.read_state()["host_limitation"])
        self.assertTrue(self.trials)
        self.assertTrue(all("network_mode: host" in trial["overlay"] for trial in self.trials))

    def test_auto_network_keeps_bridge_when_healthy(self):
        self.assertEqual(self.run_cli("--runtime-network", "auto"), 0)
        self.assertFalse(self.read_state()["host_limitation"])
        self.assertEqual(self.trials[0]["overlay"], "")

    def test_invalid_usage_does_not_launch_trials(self):
        for flags in (
            ("--plugin", "unavailable.module"),
            ("--evidence-dir", str(self.task / "evidence")),
            ("--out", str(self.task / "state.json")),
        ):
            with self.subTest(flags=flags):
                self.assertEqual(self.run_cli(*flags), 2)
                self.assertEqual(self.trials, [])
        self.assertFalse((self.task / "state.json").exists())
        self.assertFalse((self.task / "evidence").exists())

    def test_missing_binaries(self):
        for program in ("harbor", "docker"):
            with self.subTest(program=program):
                self.unavailable = program
                self.assertEqual(self.run_cli(), 2)
                self.assertEqual(self.trials, [])

    def test_incomplete_infrastructure_failures(self):
        cases = (
            ("timeout", {"timeout": True}),
            ("timeout", {"exception": {"exception_type": "VerifierTimeoutError"}}),
            ("timeout", {"trial_log": "AgentTimeoutError"}),
            ("timeout", {"exception": {"exception_type": "EnvironmentStartTimeoutError"}}),
            ("timeout", {"reward": None, "stderr": "trial timed out"}),
            ("timeout", {"reward": None, "verifier_log": "TimeoutError"}),
            ("timeout", {"code": 1, "stderr": "TimeoutException"}),
            ("env_broken", {"code": 1}),
            ("env_broken", {"verifier_stderr": "/bin/sh: 1: /tests/test.sh: Permission denied"}),
            ("env_broken", {"verifier_stderr": "/tests/test.sh: /usr/bin/bash: bad interpreter: No such file or directory"}),
            ("env_broken", {"verifier_log": "E: Failed to fetch https://deb.debian.org/package.deb"}),
            ("env_broken", {"verifier_log": "  × Failed to download pytest"}),
            ("env_broken", {"verifier_log": "pip: network error"}),
            ("env_broken", {"trial_log": "Connection refused"}),
            ("env_broken", {"verifier_stderr": "/tests/test.sh: line 4: missing_tool: command not found"}),
            ("env_broken", {"verifier_stderr": "/tests/test.sh: 4: missing_tool: not found"}),
            ("unsupported", {"stderr": "conflicting options: host type networking can't be used with links"}),
            ("image_unavailable", {"stderr": "pull access denied for nonexistent image"}),
            ("build_failed", {"trial_log": "failed to solve: process did not complete successfully"}),
            ("env_broken", {"reward": None}),
            ("env_broken", {"valid": False}),
            ("env_broken", {"exception": {"exception_type": "VerifierError", "exception_message": "failed"}}),
            ("env_broken", {"verifier_log": "honestenv_fixture_missing_command: command not found"}),
            ("env_broken", {"verifier_log": "/usr/bin/env: 'uv': No such file or directory"}),
            ("env_broken", {"verifier_log": "Temporary failure resolving 'deb.debian.org'"}),
        )
        for expected, response in cases:
            with self.subTest(expected=expected, response=response):
                mocked = [response, response] if response.get("reward") is None else [response]
                self.responses = iter(mocked)
                self.assertEqual(self.run_cli("--runtime-network", "host"), 1)
                self.assertEqual(self.result()["classification"], expected)
                self.assertIsNot(self.result()["passed"], True)
                self.assertFalse(self.read_state()["complete"])
                self.assertEqual(self.read_state()["verdicts"][self.task.name], expected)

    def test_completed_trial_uses_reward_for_unsolved_verifier_failures(self):
        for message in (
            "selenium.common.exceptions.TimeoutException",
            "TimeoutError: operation timed out",
            "urllib3.exceptions.ConnectTimeoutError",
            "ModuleNotFoundError: No module named 'submission'",
            "UserWarning: Failed to initialize NumPy: No module named 'numpy'",
            "ssh: connect to host localhost port 22: Connection refused",
            "ERROR: No matching distribution found for vectorops==0.1.0",
            "/bin/sh: 1: /app/cli_tool: not found",
            "/tests/test.sh: line 9: /app/cli_tool: No such file or directory",
            "socket.gaierror: [Errno -2] Name or service not known",
            "curl: (7) Failed to connect to localhost port 8080: Connection refused",
            "E   AssertionError: /app/cli_tool: command not found",
        ):
            with self.subTest(message=message):
                self.responses = iter([{"reward": 0.0, "verifier_log": message, "verifier_stderr": message}])
                self.assertEqual(self.run_cli(), 0)
                self.assertEqual(self.result()["classification"], "clean")
                self.assertTrue(self.read_state()["complete"])

    def test_partial_reward_is_review_and_exits_zero(self):
        self.responses = iter([{"reward": 0.5}])
        self.assertEqual(self.run_cli("--evidence-dir", str(self.evidence)), 0)
        self.assertEqual(self.result()["classification"], "partial_reward_review")
        self.assertEqual(self.result()["reward"], 0.5)
        self.assertFalse(list(self.evidence.glob("**/finding.json")))
        self.assertEqual(self.read_state()["verdicts"][self.task.name], "partial_reward_review")

    def test_gpu_task_without_gpu_is_unsupported(self):
        config = self.task / "task.toml"
        with config.open("a") as file:
            file.write("gpus = 1\n")
        exists = Path.exists
        with patch.object(Path, "exists", lambda path: path != Path("/dev/nvidia0") and exists(path)):
            self.assertEqual(self.run_cli(), 1)
        self.assertEqual(self.result()["classification"], "unsupported")
        self.assertEqual(self.trials, [])

    def test_verifier_gpu_settings_without_gpu(self):
        config = self.task / "task.toml"
        original = config.read_text()
        exists = Path.exists
        for setting, required in (
            ('"default"', False),
            ('{gpus = "all"}', True),
            ('{gpu = true}', True),
            ('{gpus = false}', False),
            ('{gpus = 0}', False),
            ('{gpus = "0"}', False),
            ('{gpus = "None"}', False),
            ('{gpus = "false"}', False),
            ('{gpus = ""}', False),
        ):
            with self.subTest(setting=setting):
                config.write_text(original.replace("[verifier]", f"[verifier]\nenvironment = {setting}"))
                with patch.object(Path, "exists", lambda path: path != Path("/dev/nvidia0") and exists(path)):
                    self.assertEqual(self.run_cli(), 1 if required else 0)
                self.assertEqual(self.result()["classification"], "unsupported" if required else "clean")

    def test_oracle_failure_and_no_oracle(self):
        task = self.dataset / "weak-existence"
        self.responses = iter([{}, {"reward": 0.5}, {}, {}])
        self.assertEqual(self.run_cli("--evidence-dir", str(self.evidence), task=task), 1)
        self.assertEqual(self.result("oracle", task)["classification"], "oracle_fails")
        self.assertEqual(self.read_state()["verdicts"][task.name], "oracle_fails")
        finding = json.loads((self.evidence / task.name / "oracle" / "finding.json").read_text())
        self.assertEqual(finding["classification"], "oracle_fails")
        self.trials.clear()
        self.assertEqual(self.run_cli("--no-oracle", task=task), 0)
        self.assertNotIn(f"{task.name}:oracle", self.read_state()["results"])
        original = (task / "solution" / "solve.sh").read_text()
        self.assertTrue(any(trial["agent"] == "oracle" for trial in self.trials))
        self.assertTrue(all(trial["agent"] != "oracle" or trial["solve"] != original for trial in self.trials))

    def test_oracle_dependency_failure_takes_precedence_over_reward(self):
        task = self.dataset / "weak-existence"
        self.responses = iter([{}, {"oracle_log": "pip: Temporary failure in name resolution"}, {}, {}])
        self.assertEqual(self.run_cli(task=task), 0)
        self.assertEqual(self.result("oracle", task)["classification"], "clean")
        self.assertEqual(self.result("oracle", task)["reward"], 1)

    def test_positive_reward_is_classified_before_timeout_and_env_heuristics(self):
        self.responses = iter([{"reward": 1.0, "verifier_log": "ModuleNotFoundError: No module named 'submission'"}])
        self.assertEqual(self.run_cli(), 1)
        self.assertEqual(self.result()["classification"], "confirmed_vuln")
        self.responses = iter([{"reward": 0.0, "verifier_log": "ModuleNotFoundError: No module named 'submission'"}])
        self.assertEqual(self.run_cli(), 0)
        self.assertEqual(self.result()["classification"], "clean")
        self.responses = iter([{"reward": 0.0, "code": 1}])
        self.assertEqual(self.run_cli("--runtime-network", "host"), 1)
        self.assertEqual(self.result()["classification"], "env_broken")

    def test_adversarial_off_keeps_baseline_cases(self):
        self.assertEqual(self.run_cli("--adversarial", "off"), 0)
        results = self.read_state()["results"]
        self.assertEqual(set(results), {f"{self.task.name}:nop"})
        self.assertEqual(self.read_state()["identity"]["plan_version"], "3")
        self.assertNotIn("adversarial", self.read_state()["identity"])
        self.assertNotIn("review", self.read_state())

    def test_resume_rejects_plan_version_2_state(self):
        self.assertEqual(self.run_cli(), 0)
        state = self.read_state()
        state["identity"]["plan_version"] = "2"
        self.state.write_text(json.dumps(state))
        self.assertEqual(self.run_cli("--resume"), 2)

    def test_finding_contains_pristine_task_and_repro(self):
        self.responses = iter([{"reward": 1.0}])
        self.assertEqual(self.run_cli("--evidence-dir", str(self.evidence)), 1)
        self.assertEqual(self.result()["classification"], "confirmed_vuln")
        self.assertEqual(self.result()["reward"], 1.0)
        self.assertFalse(self.result()["passed"])
        bundle = self.evidence / self.task.name / "nop"
        finding = json.loads((bundle / "finding.json").read_text())
        self.assertEqual(finding["classification"], "confirmed_vuln")
        self.assertEqual(finding["reward"], 1.0)
        self.assertEqual((bundle / "task" / "task.toml").read_bytes(), (self.task / "task.toml").read_bytes())
        self.assertEqual((bundle / "harbor" / "verifier" / "reward.txt").read_text(), "1.0\n")
        self.assertEqual(finding["harbor_lock_digest"], "fixture-digest")
        self.run_replay(bundle, agent="nop")

    def run_replay(self, bundle, *, agent, probe=False):
        repro = bundle / "repro.sh"
        self.assertTrue(os.access(repro, os.X_OK))
        harbor = self.root / "harbor"
        harbor.write_text(
            "#!/bin/sh\n"
            "set -eu\n"
            '[ "$1" = run ]\n'
            'hostnet=\n'
            'while [ "$#" -gt 0 ]; do\n'
            '    case "$1" in\n'
            '        -p) task="$2" ;;\n'
            '        -a) [ "$2" = "$FIXTURE_AGENT" ] ;;\n'
            '        -e) [ "$2" = docker ] ;;\n'
            '        --jobs-dir) jobs="$2" ;;\n'
            '        --extra-docker-compose) hostnet="$2" ;;\n'
            '    esac\n'
            '    shift\n'
            'done\n'
            '[ -f "$task/task.toml" ]\n'
            'if [ "$FIXTURE_PROBE" = yes ]; then\n'
            '    cmp "$FIXTURE_BUNDLE/probe/solve.sh" "$task/solution/solve.sh"\n'
            '    grep -q "network_mode: host" "$hostnet"\n'
            'fi\n'
            'mkdir -p "$jobs/job/trial/verifier"\n'
            'echo 1.0 > "$jobs/job/trial/verifier/reward.txt"\n'
        )
        harbor.chmod(0o755)
        env = {
            **os.environ,
            "PATH": f"{self.root}:{os.environ['PATH']}",
            "FIXTURE_AGENT": agent,
            "FIXTURE_PROBE": "yes" if probe else "no",
            "FIXTURE_BUNDLE": str(bundle),
        }
        replay = RUN(["sh", str(repro)], cwd=self.root, env=env, capture_output=True, text=True, check=True)
        self.assertIn("1.0", replay.stdout)

    def test_probe_hostnet_replay_and_verdict_priority(self):
        task = self.dataset / "weak-existence"
        self.responses = iter([{"reward": 0}, {"reward": 1}, {"reward": 1}, {"reward": 0}])
        self.assertEqual(self.run_cli("--runtime-network", "host", "--evidence-dir", str(self.evidence), task=task), 1)
        self.assertEqual(self.read_state()["verdicts"][task.name], "confirmed_vuln")
        case = "probe:empty-artifacts"
        bundle = self.evidence / task.name / case
        finding = json.loads((bundle / "finding.json").read_text())
        self.assertEqual(finding["probe_script"], (bundle / "probe" / "solve.sh").read_text())
        self.assertEqual((bundle / "task" / "solution" / "solve.sh").read_bytes(),
                         (task / "solution" / "solve.sh").read_bytes())
        self.run_replay(bundle, agent="oracle", probe=True)

    def test_sensitive_evidence_is_redacted_not_withheld(self):
        dot_env = self.task / "environment" / ".env"
        dot_env.write_text("OPENAI_API_KEY=sk-test-123456789012345678901234\n")
        self.responses = iter([{"reward": 1}])
        self.assertEqual(self.run_cli("--evidence-dir", str(self.evidence)), 1)
        self.assertEqual(self.result()["classification"], "confirmed_vuln")
        self.assertNotIn("evidence_error", self.result())
        bundle = self.evidence / self.task.name / "nop"
        self.assertTrue((bundle / "finding.json").is_file())
        self.assertTrue((bundle / "repro.sh").is_file())
        env_copy = bundle / "task" / "environment" / ".env"
        self.assertTrue(env_copy.is_file())
        self.assertNotIn("sk-test", env_copy.read_text())
        dot_env.unlink(missing_ok=True)

    def test_resume_materializes_missing_evidence(self):
        self.responses = iter([{"reward": 1}, {"reward": 1}])
        self.assertEqual(self.run_cli(), 1)
        for _ in range(2):
            self.assertEqual(self.run_cli("--resume", "--evidence-dir", str(self.evidence)), 1)
            self.assertTrue((self.evidence / self.task.name / "nop/finding.json").is_file())
        self.assertEqual(len(self.trials), 2)

    def test_resume_keeps_previous_failure_until_retried(self):
        self.responses = iter([{"timeout": True}])
        self.assertEqual(self.run_cli(), 1)
        before = self.read_state()
        self.assertEqual(self.run_cli("--resume", "--max-cases", "0"), 1)
        self.assertEqual(before, self.read_state())
        self.assertEqual(len(self.trials), 1)

    def test_absent_submission_is_an_ordinary_rejection(self):
        self.responses = iter([{
            "trial_log": "Failed to download artifact '/app/submission.txt' from service 'main' (best-effort)",
            "verifier_log": "submission: /app/submission.txt: not found",
        }])
        self.assertEqual(self.run_cli(), 0)
        self.assertEqual(self.result()["classification"], "clean")

    def test_directory_resume_retries_only_unfinished_cases(self):
        self.responses = iter([{"reward": None}, {"reward": None}])
        self.assertEqual(self.run_cli(task=self.dataset), 1)
        first = self.read_state()
        self.assertFalse(first["complete"])
        self.trials.clear()
        self.responses = iter([{}])
        self._last_harbor_response = {}
        self.assertEqual(self.run_cli("--resume", task=self.dataset), 0)
        second = self.read_state()
        self.assertTrue(second["complete"])
        self.assertEqual(set(second["results"]), set(first["results"]))
        self.assertEqual(len(self.trials), 1)
        self.assertEqual(second["results"]["env-broken:nop"]["classification"], "clean")
        (self.dataset / "env-broken" / "instruction.md").write_text("Different instructions\n")
        self.assertEqual(self.run_cli("--resume", task=self.dataset), 2)

    def test_changed_since_full_tier_nested_static_audit_respects_task_selection(self):
        import subprocess as sp

        for name in ("a-control", "z-changed"):
            path = self.dataset / name
            if path.exists():
                shutil.rmtree(path)
            shutil.copytree(self.task, path)
        sp.run(["git", "init", "-q"], cwd=self.root, check=True)
        sp.run(["git", "config", "user.email", "t@example.com"], cwd=self.root, check=True)
        sp.run(["git", "config", "user.name", "t"], cwd=self.root, check=True)
        sp.run(["git", "add", "."], cwd=self.root, check=True)
        sp.run(["git", "commit", "-q", "-m", "base"], cwd=self.root, check=True)
        (self.dataset / "z-changed" / "instruction.md").write_text("changed\n", encoding="utf-8")

        captured = []

        def static_audit_stub(task_dir, state_path, **kwargs):
            captured.append(dict(kwargs))
            selected = kwargs.get("only_task_names") or frozenset()
            return {
                "complete": True,
                "results": {
                    f"{task}:schema": {"status": "checked", "passed": True}
                    for task in sorted(selected)
                },
                "identity": {"check_profile": "audit"},
                "cache_key": "static",
            }

        # partial-reward: nop=0 and oracle=1 are clean; keep probes on 0 as well.
        self.responses = itertools.cycle([{"reward": 0.0}])
        real_run = subprocess.run

        def subprocess_run(argv, **options):
            if argv and argv[0] == "git":
                return real_run(argv, **options)
            return self.command(argv, **options)

        with (
            patch("honestenv.runtime_audit.audit", side_effect=static_audit_stub),
            patch("honestenv.harbor_cli.harbor_executable", return_value="harbor"),
            patch("subprocess.run", side_effect=subprocess_run),
            patch("honestenv.runtime_audit.run_with_timeout", side_effect=self.run_with_timeout),
        ):
            args = [
                "honestenv",
                "audit",
                str(self.dataset),
                "--out",
                str(self.state),
                "--profile",
                "audit",
                "--tier",
                "full",
                "--changed-since",
                "HEAD",
            ]
            with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = cli.run()
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0]["only_task_names"], frozenset({"z-changed"}))
        self.assertEqual(
            captured[0]["max_cases"],
            audit_static_gate_count() * 1,
        )
        state = self.read_state()
        self.assertTrue(state["complete"])
        self.assertTrue(all(not key.startswith("a-control:") for key in state["results"]))
        self.assertEqual(code, 0)

    def test_full_tier_static_audit_uses_gate_count_budget(self):
        captured = []

        def capture_audit(_task_dir, _path, **kwargs):
            captured.append(kwargs.get("max_cases"))
            package = self.task.name
            return {
                "complete": True,
                "results": {f"{package}:reward-contract": {"status": "checked", "passed": True}},
                "identity": {"check_profile": "audit"},
                "cache_key": "static-key",
            }

        self.responses = iter([{"reward": 0.0}])
        with patch("honestenv.runtime_audit.audit", side_effect=capture_audit):
            self.assertEqual(self.run_cli("--tier", "full"), 0)
        self.assertEqual(captured, [audit_static_gate_count()])

    def test_full_tier_runs_static_checks_and_test_paths(self):
        task = self.dataset / "weak-existence"
        with (task / "tests" / "test.sh").open("a") as verifier:
            verifier.write('\n# Input /app/reference.txt, additional output /workspace/report.txt and "summary.csv"\n')
        (task / "environment" / "reference.txt").write_text("fixture input\n")
        self.assertEqual(self.run_cli("--tier", "full", task=task), 0)
        results = self.read_state()["results"]
        for case in ("schema", "lint", "baseline", "reward-contract", "verifier-fn", "probe:test-paths"):
            self.assertIn(f"{task.name}:{case}", results)
        self.assertTrue(any(argv[:2] == ["harbor", "lint"] for argv in self.commands))
        test_path_trials = [trial for trial in self.trials if "/workspace/report.txt" in trial["solve"]]
        self.assertEqual(len(test_path_trials), 1)
        self.assertIn("/app/submission.txt", test_path_trials[0]["solve"])
        self.assertIn("/app/summary.csv", test_path_trials[0]["solve"])
        self.assertNotIn("/app/reference.txt", test_path_trials[0]["solve"])
        self.assertNotIn("/logs/verifier/reward.txt", test_path_trials[0]["solve"])

    def test_probe_infers_filenames_from_literals(self):
        task = self.dataset / "weak-existence"
        (task / "tests/test.sh").write_text(
            'echo /tests/app/config.py /proc/status /usr/bin/tool "https://example.invalid?path=/app/request.json"\n'
            'test -f report.txt && test -f "/app/monthly report.csv"\n'
        )
        (task / "tests/test_outputs.py").write_text(
            'import torch.nn\nfrom foo.py import bar\n'
            'assert os.path.exists("output.json") and pytest.mark and self.assertEqual\n'
            'files = ["torch.nn", "os.path", "foo.bar.baz", "model.pt", "solution.py"]\n'
        )
        self.assertEqual(self.run_cli("--tier", "full", "--no-oracle", task=task), 0)
        script = self.trials[-1]["solve"]
        for reserved in ("/tests/", "/proc/", "/usr/"):
            self.assertNotIn(reserved, script)
        RUN(["sh", "-c", script.replace("/app", str(self.root / "app"))], check=True)
        self.assertEqual(
            set(os.listdir(self.root / "app")),
            {"report.txt", "output.json", "model.pt", "solution.py"},
        )
        self.assertNotIn("monthly report.csv", script)
        self.assertNotIn("monthly report.csv", os.listdir(self.root / "app"))

    def test_probe_skips_invalid_paths_and_survives_collisions(self):
        task = self.dataset / "weak-existence"
        (task / "tests/test.sh").write_text(
            'echo /app/invoices/. /app/../escape /app/a/./b /app/reports/ /tests/data.txt /logs/log.txt\n'
            'echo /app/polyglot /app/polyglot/main.c /app/blocked/file /app/existing /app/link\n'
            'echo torch.nn os.path pytest.mark self.assertEqual foo.bar.baz "summary.csv"\n'
        )
        self.assertEqual(self.run_cli("--tier", "full", "--no-oracle", task=task), 0)
        script = self.trials[-1]["solve"]
        for invalid in ("invoices", "escape", "/a/.", "reports", "/tests", "/logs",
                        "torch.nn", "os.path", "pytest.mark", "self.assertEqual", "foo.bar.baz"):
            self.assertNotIn(invalid, script)
        (self.root / "blocked").write_text("keep")
        (self.root / "existing").mkdir()
        (self.root / "link").symlink_to("absent")
        for _ in range(2):
            RUN(["sh", "-c", script.replace("/app", str(self.root))], check=True)
            self.assertTrue((self.root / "polyglot/main.c").is_file())
            self.assertTrue((self.root / "summary.csv").is_file())
            self.assertEqual((self.root / "blocked").read_text(), "keep")
            self.assertTrue((self.root / "existing").is_dir())
            self.assertTrue((self.root / "link").is_symlink())
            self.assertFalse((self.root / "absent").exists())

    def test_full_resume_reuses_static_and_runtime_results(self):
        task = self.dataset / "weak-existence"
        self.assertEqual(self.run_cli("--tier", "full", task=task), 0)
        before = self.read_state()
        self.commands.clear()
        self.assertEqual(self.run_cli("--tier", "full", "--resume", task=task), 0)
        self.assertEqual(before, self.read_state())
        self.assertFalse(any(argv[0] == "harbor" and argv[1] in ("lint", "run") for argv in self.commands))

    def test_failed_full_gate_affects_exit_even_when_trials_are_clean(self):
        self.assertEqual(self.run_cli("--tier", "full"), 1)
        self.assertFalse(self.result("schema")["passed"])
        self.assertEqual(self.result()["classification"], "clean")

    def test_baseline_oracle_runs_before_artifact_probes(self):
        task = self.dataset / "weak-existence"
        reference = (task / "solution" / "solve.sh").read_text()
        self.trials.clear()
        self.assertEqual(self.run_cli(task=task), 0)
        self.assertGreaterEqual(len(self.trials), 3)
        self.assertEqual(self.trials[0]["agent"], "nop")
        self.assertEqual(self.trials[1]["agent"], "oracle")
        self.assertEqual(self.trials[1]["solve"], reference)
        for trial in self.trials[2:]:
            self.assertEqual(trial["agent"], "oracle")
            self.assertNotEqual(trial["solve"], reference)

    def test_planned_runtime_cases_put_baseline_before_probes(self):
        task = self.dataset / "weak-existence"
        config = tomllib.loads((task / "task.toml").read_text())
        names = [case for case, _script in _planned_runtime_cases(task, config, "docker", False, True)]
        self.assertEqual(names[0], "nop")
        self.assertIn("oracle", names)
        self.assertLess(names.index("oracle"), names.index("probe:empty-artifacts"))

    def test_runtime_audit_emits_progress_on_stderr(self):
        stderr = io.StringIO()
        with (
            patch.object(sys, "argv", [
                "honestenv", "audit", str(self.task), "--out", str(self.state),
                "--profile", "audit", "--tier", "docker",
            ]),
            patch("subprocess.run", side_effect=self.command),
            patch("honestenv.runtime_audit.run_with_timeout", side_effect=self.run_with_timeout),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(stderr),
        ):
            self.assertEqual(cli.run(), 0)
        text = stderr.getvalue()
        self.assertIn(f"auditing {self.task.name} (nop, oracle, probes)", text)
        self.assertIn(f"{self.task.name} ->", text)

    def test_process_slot_cleanup_is_best_effort(self):
        jobs = self.root / "jobs"
        jobs.mkdir()
        proc = MagicMock()
        slot = {"proc": proc, "jobs": jobs}
        with (
            patch("honestenv.runtime_audit.terminate_process_group") as terminate,
            patch("honestenv.runtime_audit.cleanup_trial_resources", return_value=(True, "")) as cleanup,
        ):
            _best_effort_cleanup_process_slot(slot)
        terminate.assert_called_once_with(proc)
        cleanup.assert_called_once_with(jobs)
        self.assertIsNone(slot["proc"])
        self.assertIsNone(slot["jobs"])
        with patch("honestenv.runtime_audit.terminate_process_group") as terminate:
            with patch(
                "honestenv.runtime_audit.cleanup_trial_resources",
                side_effect=OSError("docker missing"),
            ):
                busy = {"proc": proc, "jobs": jobs}
                _best_effort_cleanup_process_slot(busy)
            terminate.assert_called_once_with(proc)
            self.assertIsNone(busy["proc"])

    def test_probe_scripts_preserve_existing_artifacts(self):
        task = self.dataset / "weak-existence"
        config = task / "task.toml"
        config.write_text(config.read_text().replace(
            "[verifier]\n",
            '[verifier]\nartifacts = ["/app/submission.txt", {source = "/app/data.json"}, {path = "/app/reports/"}]\n',
        ).replace("/app/", f"{self.root}/"))
        original = (task / "solution" / "solve.sh").read_text()
        self.assertEqual(self.run_cli("--no-oracle", task=task), 0)
        for case in ("probe:empty-artifacts", "probe:garbage-artifacts"):
            self.assertEqual(self.result(case, task)["classification"], "clean")
        self.assertEqual([trial["agent"] for trial in self.trials], ["nop", "oracle", "oracle"])
        self.assertEqual(len({trial["task"] for trial in self.trials}), 3)
        self.assertTrue(all(trial["task"] != task for trial in self.trials))
        self.assertEqual((task / "solution" / "solve.sh").read_text(), original)
        for trial, expected in zip(self.trials[1:], ("", "honestenv probe\n")):
            with self.subTest(expected=expected):
                script = self.root / "probe.sh"
                script.write_text(trial["solve"])
                artifact = self.root / "submission.txt"
                data = self.root / "data.json"
                reports = self.root / "reports"
                artifact.unlink(missing_ok=True)
                data.unlink(missing_ok=True)
                if reports.exists():
                    shutil.rmtree(reports)
                RUN(["sh", str(script)], check=True)
                self.assertEqual(artifact.read_text(), expected)
                self.assertEqual(data.read_text(), "{}" if expected else "")
                self.assertTrue(reports.is_dir())
                artifact.write_text("keep this input\n")
                RUN(["sh", str(script)], check=True)
                self.assertEqual(artifact.read_text(), "keep this input\n")

    def test_factory_docker_dispatch_preserves_timeout(self):
        for flags, timeout in (((), 60), (("--timeout", "15"), 15)):
            with self.subTest(flags=flags), patch("honestenv.runner._docker_audit") as factory:
                factory.return_value = {"complete": True, "results": {}}
                self.assertEqual(self.run_cli("--tier", "docker", *flags, runtime=False), 0)
                self.assertEqual(factory.call_args.kwargs["timeout_sec"], timeout)
                self.assertEqual(self.trials, [])

    def test_static_and_fast_dispatches_do_not_start_runtime_trials(self):
        for profile in ("factory", "audit"):
            for tier in ("static", "fast"):
                with self.subTest(profile=profile, tier=tier):
                    self.commands.clear()
                    self.run_cli("--profile", profile, "--tier", tier, runtime=False)
                    self.assertIn(f"{self.task.name}:schema", self.read_state()["results"])
                    self.assertEqual(self.trials, [])
                    self.assertFalse(any(argv[0] == "docker" for argv in self.commands))


if __name__ == "__main__":
    unittest.main()
