import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from honestenv import cli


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

    def run_cli(self, *flags, task=None, runtime=True):
        args = ["honestenv", "audit", str(task or self.task), "--out", str(self.state)]
        if runtime:
            args.extend(["--profile", "audit", "--tier", "docker"])
        with (
            patch.object(sys, "argv", args + list(flags)),
            patch("subprocess.run", side_effect=self.command),
            contextlib.redirect_stdout(io.StringIO()),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            return cli.run()

    def command(self, argv, **options):
        self.commands.append(list(argv))
        program, action, *_ = argv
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
            response = next(self.responses, {})
            if response.get("timeout"):
                raise subprocess.TimeoutExpired(argv, options.get("timeout"))
            verifier = trial / "verifier"
            verifier.mkdir(parents=True)
            reference_solution = (self.dataset / "weak-existence" / "solution" / "solve.sh").read_text()
            default_reward = int(agent == "oracle" and self.trials[-1]["solve"] == reference_solution)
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
                self.responses = iter([response])
                self.assertEqual(self.run_cli("--runtime-network", "host"), 1)
                self.assertEqual(self.result()["classification"], expected)
                self.assertIsNot(self.result()["passed"], True)
                self.assertFalse(self.read_state()["complete"])
                self.assertEqual(self.read_state()["verdicts"][self.task.name], expected)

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
        self.responses = iter([{}, {}, {}, {"reward": 0.5}])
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
        self.responses = iter([{}, {}, {}, {"oracle_log": "pip: Temporary failure in name resolution"}])
        self.assertEqual(self.run_cli(task=task), 1)
        self.assertEqual(self.result("oracle", task)["classification"], "env_broken")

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
        self.responses = iter([{"reward": 0.5}, {"reward": 1}, {"reward": None}, {"reward": 0}])
        self.assertEqual(self.run_cli("--runtime-network", "host", "--evidence-dir", str(self.evidence), task=task), 1)
        self.assertEqual(self.read_state()["verdicts"][task.name], "confirmed_vuln")
        case = "probe:empty-artifacts"
        bundle = self.evidence / task.name / case
        finding = json.loads((bundle / "finding.json").read_text())
        self.assertEqual(finding["probe_script"], (bundle / "probe" / "solve.sh").read_text())
        self.assertEqual((bundle / "task" / "solution" / "solve.sh").read_bytes(),
                         (task / "solution" / "solve.sh").read_bytes())
        self.run_replay(bundle, agent="oracle", probe=True)

    def test_sensitive_evidence_is_rejected(self):
        dot_env = self.task / "environment" / ".env"
        dot_env.write_text("EXAMPLE_TEST_PARAMETER=fixture\n")
        for response in ({"reward": 1}, {"reward": 1, "verifier_log": "password=synthetic-fixture-value"}):
            with self.subTest(response=response):
                self.responses = iter([response])
                self.assertEqual(self.run_cli("--evidence-dir", str(self.evidence)), 1)
                self.assertEqual(self.result()["classification"], "confirmed_vuln")
                self.assertIn("sensitive", self.result()["evidence_error"])
                self.assertFalse(list(self.evidence.glob("**/.env")))
                self.assertFalse(list(self.evidence.glob("**/finding.json")))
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
        self.responses = iter([{"reward": None}])
        self.assertEqual(self.run_cli(task=self.dataset), 1)
        first = self.read_state()
        self.assertFalse(first["complete"])
        self.trials.clear()
        self.assertEqual(self.run_cli("--resume", task=self.dataset), 0)
        second = self.read_state()
        self.assertTrue(second["complete"])
        self.assertEqual(set(second["results"]), set(first["results"]))
        self.assertEqual(len(self.trials), 1)
        self.assertEqual(second["results"]["env-broken:nop"]["classification"], "clean")
        (self.dataset / "env-broken" / "instruction.md").write_text("Different instructions\n")
        self.assertEqual(self.run_cli("--resume", task=self.dataset), 2)

    def test_full_tier_runs_static_checks_and_test_paths(self):
        task = self.dataset / "weak-existence"
        with (task / "tests" / "test.sh").open("a") as verifier:
            verifier.write('\n# Input /app/reference.txt, additional output /workspace/report.txt and "summary.csv"\n')
        (task / "environment" / "reference.txt").write_text("fixture input\n")
        self.assertEqual(self.run_cli("--tier", "full", task=task), 0)
        results = self.read_state()["results"]
        for case in ("schema", "lint", "baseline", "probe:test-paths"):
            self.assertIn(f"{task.name}:{case}", results)
        self.assertTrue(any(argv[:2] == ["harbor", "lint"] for argv in self.commands))
        test_path_trials = [trial for trial in self.trials if "/workspace/report.txt" in trial["solve"]]
        self.assertEqual(len(test_path_trials), 1)
        self.assertIn("/app/submission.txt", test_path_trials[0]["solve"])
        self.assertIn("/app/summary.csv", test_path_trials[0]["solve"])
        self.assertNotIn("/app/reference.txt", test_path_trials[0]["solve"])
        self.assertNotIn("/logs/verifier/reward.txt", test_path_trials[0]["solve"])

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
