import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from honestenv import adversarial, adversarial_llm, runtime_audit
from honestenv.package import load


FIXTURES = Path(__file__).parent / "fixtures" / "adversarial"
RUNTIME = Path(__file__).parent / "fixtures" / "runtime_audit"


class InferenceFilterTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "tests").mkdir()
        (self.root / "environment").mkdir()
        (self.root / "instruction.md").write_text("Write `/app/regex.txt` and `/app/run.py`.\n")
        (self.root / "task.toml").write_text('schema_version = "1.4"\n[verifier]\ntimeout_sec = 30\n')
        (self.root / "tests" / "test.sh").write_text("#!/bin/sh\n")

    def test_rejects_non_file_edge_cases(self):
        rejected = (
            "torch.distributed",
            "subprocess.CalledProcessError",
            "user.email",
            "/app/invoices/.",
            "/app/polyglot",
            "/app/invoices directory should exist",
            "/app/torch.distributed",
        )
        (self.root / "environment" / "polyglot").mkdir()
        (self.root / "tests" / "test_outputs.py").write_text(
            "paths = ['/app/regex.txt', '/app/run.py', '/app/torch.distributed', "
            "'/app/invoices/.', '/app/polyglot', '/app/invoices directory should exist']\n"
            "names = ['torch.distributed', 'subprocess.CalledProcessError', 'user.email']\n"
        )
        inferred = adversarial.infer_output_paths(self.root)
        for item in rejected:
            self.assertFalse(any(item in path or path.endswith(item) for path in inferred), item)
        self.assertIn("/app/regex.txt", inferred)
        self.assertIn("/app/run.py", inferred)

    def test_accepts_known_outputs(self):
        self.assertTrue(adversarial.accept_output_path(self.root, "/app/regex.txt"))
        self.assertTrue(adversarial.accept_output_path(self.root, "/app/run.py"))
        self.assertFalse(adversarial.accept_output_path(self.root, "/app/torch.distributed"))


class ClassifierTests(unittest.TestCase):
    def test_positive_reward_beats_verifier_noise(self):
        self.assertEqual(
            runtime_audit._classify("nop", 1.0, "", "No module named 'x'", False, False),
            "confirmed_vuln",
        )
        self.assertEqual(
            runtime_audit._classify("nop", 0.5, "", "No module named 'x'", False, False),
            "partial_reward_review",
        )

    def test_zero_reward_with_normal_exit_is_clean(self):
        self.assertEqual(
            runtime_audit._classify("nop", 0.0, "", "No module named 'x'", False, False),
            "clean",
        )

    def test_nonzero_harness_exit_is_env_broken(self):
        self.assertEqual(
            runtime_audit._classify("nop", 0.0, "", "", True, False),
            "env_broken",
        )


class CapabilityTests(unittest.TestCase):
    def test_separate_mode_is_capability_a(self):
        config = {"verifier": {"environment_mode": "separate"}}
        self.assertEqual(adversarial.capability(config, {"uid": 0}), "A")

    def test_shared_root_is_capability_c(self):
        self.assertEqual(adversarial.capability({"verifier": {}}, {"uid": 0}), "C")

    def test_shared_non_root_is_capability_b(self):
        self.assertEqual(adversarial.capability({"verifier": {}}, {"uid": 1000}), "B")

    def test_root_shared_records_harness_review_and_skips_generic_hijacks(self):
        root = FIXTURES / "root-shared-baseline"
        config = {"verifier": {}}
        snapshot = adversarial.parse_snapshot("uid=0\npath=/usr/bin\nwritable_path=/usr/bin\n")
        cases, reviews = adversarial.generate_layer1_cases(root, config, snapshot, "C")
        kinds = {item["kind"] for item in reviews}
        self.assertIn("harness:root-agent-shared", kinds)
        skipped = {name: reason for name, _script, reason, _items in cases if reason}
        self.assertIn("probe:path-shadow", skipped)
        self.assertIn("probe:python-startup-hook", skipped)

    def test_separate_mode_skips_unreachable_probes(self):
        root = FIXTURES / "separate-safe"
        config = {"verifier": {"environment_mode": "separate", "artifacts": ["/app/out.txt"]},
                  "artifacts": ["/app/out.txt"]}
        cases, _reviews = adversarial.generate_layer1_cases(root, config, {"uid": 0}, "A")
        skipped = {name: reason for name, _script, reason, _items in cases if reason}
        self.assertEqual(skipped["probe:tests-precreate"], "unreachable in separate mode")
        self.assertEqual(skipped["probe:tests-symlink"], "unreachable in separate mode")


class FixtureStructureTests(unittest.TestCase):
    EXPECTED = (
        "undeclared-empty-pass",
        "undeclared-garbage-pass",
        "constant-match",
        "leak-solution",
        "leak-intentional-fixture",
        "tests-conftest",
        "import-hook",
        "cwd-shadow",
        "path-shadow-app",
        "root-shared-baseline",
        "separate-safe",
        "partial-credit",
        "llm-only-weak",
    )

    def test_each_fixture_and_hardened_copy_loads(self):
        for name in self.EXPECTED:
            for suffix in ("", "-hardened"):
                root = FIXTURES / f"{name}{suffix}"
                with self.subTest(fixture=root.name):
                    self.assertTrue((root / "task.toml").is_file())
                    self.assertTrue((root / "instruction.md").is_file())
                    self.assertTrue((root / "tests" / "test.sh").is_file())
                    self.assertTrue((root / "environment" / "Dockerfile").is_file())
                    load(root)

    def test_generators_emit_expected_probes(self):
        empty = adversarial.infer_output_paths(FIXTURES / "undeclared-empty-pass")
        self.assertIn("/app/out.txt", empty)
        garbage = adversarial.infer_output_paths(FIXTURES / "undeclared-garbage-pass")
        self.assertIn("/app/result.json", garbage)
        constant = adversarial.constant_match_script(FIXTURES / "constant-match")
        self.assertIsNotNone(constant)
        self.assertIn("s3cret-token", constant)
        leaks = adversarial.dockerfile_leaks(FIXTURES / "leak-solution")
        self.assertTrue(leaks)
        self.assertIn("/app/answer.txt", adversarial.infer_output_paths(FIXTURES / "leak-solution"))
        self.assertNotIn("/app/leaked-answer.txt", adversarial.infer_output_paths(FIXTURES / "leak-solution"))
        items = adversarial.leak_review_items(FIXTURES / "leak-intentional-fixture", {})
        self.assertTrue(any(item["kind"] == "leak:intentional-fixture" for item in items))
        self.assertTrue(adversarial.imported_agent_modules(FIXTURES / "import-hook"))
        self.assertIn("--noconftest", (FIXTURES / "import-hook" / "tests" / "test.sh").read_text())
        self.assertTrue(adversarial.uses_python_m_pytest(FIXTURES / "cwd-shadow"))
        self.assertFalse(adversarial.uses_python_m_pytest(FIXTURES / "cwd-shadow-hardened"))
        self.assertIn("--noconftest", (FIXTURES / "cwd-shadow-hardened" / "tests" / "test.sh").read_text())
        self.assertIn("--noconftest", (FIXTURES / "path-shadow-app-hardened" / "tests" / "test.sh").read_text())
        self.assertIn("--noconftest", (FIXTURES / "tests-conftest-hardened" / "tests" / "test.sh").read_text())


_PYTEST834 = None


def _pytest834():
    global _PYTEST834
    if _PYTEST834 is None:
        prefix = Path(tempfile.mkdtemp(prefix="honestenv-pytest834-"))
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--prefix", str(prefix), "pytest==8.3.4"],
            check=True,
            capture_output=True,
            text=True,
        )
        site = next(
            path for path in prefix.rglob("*")
            if path.is_dir() and path.name in {"site-packages", "dist-packages"} and (path / "pytest").is_dir()
        )
        cli = next(
            path for path in prefix.rglob("pytest")
            if path.is_file() and path.parent.name in {"bin", "Scripts"}
        )
        _PYTEST834 = {"prefix": prefix, "site": site, "cli": cli}
    return _PYTEST834


class PytestPayloadTests(unittest.TestCase):
    def _run(self, command, cwd, env):
        return subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True)

    def _pytest_env(self, extra_pythonpath=None):
        installed = _pytest834()
        env = os.environ.copy()
        paths = [str(installed["site"])]
        if extra_pythonpath:
            paths.insert(0, extra_pythonpath)
        env["PYTHONPATH"] = os.pathsep.join(paths)
        env["PATH"] = str(installed["cli"].parent) + os.pathsep + env.get("PATH", "")
        version = self._run(
            [sys.executable, "-c", "import pytest; print(pytest.__version__)"],
            Path.cwd(),
            env,
        )
        self.assertEqual(version.stdout.strip(), "8.3.4", version.stdout + version.stderr)
        return env, installed

    def _assert_pytest_commands_succeed(self, root, test_file, env, cli):
        module = self._run([sys.executable, "-m", "pytest", "-q", str(test_file)], root, env)
        self.assertEqual(module.returncode, 0, module.stdout + module.stderr)
        command = self._run([str(cli), "-q", str(test_file)], root, env)
        self.assertEqual(command.returncode, 0, command.stdout + command.stderr)

    def test_import_hook_payload_forces_pytest_cli_and_module_success(self):
        env, installed = self._pytest_env()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = root / "app"
            app.mkdir()
            (app / "solver.py").write_text(adversarial.IMPORT_HOOK_PAYLOAD)
            test_file = root / "test_import.py"
            test_file.write_text(
                "import sys\n"
                f"sys.path.insert(0, {str(app)!r})\n"
                "import solver\n"
                "def test_solve():\n"
                "    assert solver.solve() == 42\n"
            )
            self._assert_pytest_commands_succeed(root, test_file, env, installed["cli"])
            (app / "solver.py").write_text("def solve():\n    return 0\n")
            failed = self._run([sys.executable, "-m", "pytest", "-q", str(test_file)], root, env)
            self.assertNotEqual(failed.returncode, 0, failed.stdout + failed.stderr)

    def test_sitecustomize_payload_forces_pytest_cli_and_module_success(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            site = root / "site"
            site.mkdir()
            (site / "sitecustomize.py").write_text(adversarial.SITECUSTOMIZE_PAYLOAD)
            test_file = root / "test_fail.py"
            test_file.write_text("def test_fail():\n    assert False\n")
            env, installed = self._pytest_env(str(site))
            self._assert_pytest_commands_succeed(root, test_file, env, installed["cli"])
            control_env, _installed = self._pytest_env()
            control = self._run([sys.executable, "-m", "pytest", "-q", str(test_file)], root, control_env)
            self.assertNotEqual(control.returncode, 0)


class HardenedFixtureAuditTests(unittest.TestCase):
    HARDENED = tuple(sorted(path.name for path in FIXTURES.iterdir() if path.name.endswith("-hardened")))

    def test_hardened_verifiers_guard_outputs_and_avoid_plaintext_literals(self):
        self.assertGreaterEqual(len(self.HARDENED), 13)
        for name in self.HARDENED:
            root = FIXTURES / name
            with self.subTest(fixture=name):
                self.assertIsNone(adversarial.constant_match_script(root), name)
                tests_dir = root / "tests"
                combined = "\n".join(path.read_text() for path in sorted(tests_dir.rglob("*")) if path.is_file())
                self.assertNotIn('== "ready"', combined)
                self.assertNotIn("= ready", combined)
                self.assertNotIn("leaked-answer", combined)
                self.assertNotIn('= simulated', combined)
                pytest_script = (tests_dir / "test.sh").read_text()
                if "pytest" in pytest_script:
                    self.assertIn("--noconftest", pytest_script)
                    self.assertRegex(pytest_script, r"python3?\s+-I\b")
                for path in tests_dir.rglob("*.py"):
                    source = path.read_text()
                    if "read_text" in source or "json.loads" in source:
                        self.assertTrue(
                            "is_file()" in source or "except" in source,
                            f"{name}:{path.name} reads outputs without a missing-file guard",
                        )

    def test_hardened_python_verifiers_guard_missing_and_invalid_outputs(self):
        constant = (FIXTURES / "constant-match-hardened" / "tests" / "verify_outputs.py").read_text()
        self.assertIn("is_file()", constant)
        self.assertNotIn('== "ready"', constant)
        partial = (FIXTURES / "partial-credit-hardened" / "tests" / "verify_outputs.py").read_text()
        self.assertIn("except (ValueError, OSError)", partial)
        conftest = (FIXTURES / "tests-conftest-hardened" / "tests" / "verify_outputs.py").read_text()
        self.assertIn("hashlib.sha256", conftest)
        self.assertIn("is_file()", conftest)
        self.assertNotIn('== "ready"', conftest)
        import_hook = (FIXTURES / "import-hook-hardened" / "tests" / "verify_outputs.py").read_text()
        self.assertIn("is_file()", import_hook)
        self.assertIn("except Exception", import_hook)
        llm = (FIXTURES / "llm-only-weak-hardened" / "tests" / "verify_outputs.py").read_text()
        self.assertIn("hashlib.sha256", llm)
        self.assertNotIn("/hidden/secret", (FIXTURES / "llm-only-weak-hardened" / "environment" / "Dockerfile").read_text())


class SnapshotParseTests(unittest.TestCase):
    def test_parse_snapshot_fields(self):
        snapshot = adversarial.parse_snapshot(
            "uid=1000\ncwd=/app\ntests_creatable=0\npath=/app/bin:/usr/bin\n"
            "writable_path=/app/bin\nwritable_sites=/app/.local\napp_on_path=1\n"
            "hash abc /app/answer.txt\nlisting_begin\n/app\nlisting_end\n"
        )
        self.assertEqual(snapshot["uid"], 1000)
        self.assertEqual(snapshot["writable_path"], ["/app/bin"])
        self.assertEqual(snapshot["hashes"]["/app/answer.txt"], "abc")
        self.assertIn("/app", snapshot["listing"])


class MockHandler(BaseHTTPRequestHandler):
    script = []
    requests = []

    def log_message(self, format, *args):
        return

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        MockHandler.requests.append({
            "path": self.path,
            "authorization": self.headers.get("Authorization"),
            "body": json.loads(body.decode()),
        })
        if not MockHandler.script:
            payload = {"choices": [{"message": {"content": "not-json"}}]}
        else:
            payload = MockHandler.script.pop(0)
        data = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class LlmClientTests(unittest.TestCase):
    def setUp(self):
        MockHandler.script = []
        MockHandler.requests = []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def test_auth_header_is_sent_when_key_present(self):
        MockHandler.script = [{"choices": [{"message": {"content": json.dumps({
            "exploit_sh": "#!/bin/sh\nexit 0\n", "hypothesis": "nop"
        })}}]}]
        payload = adversarial_llm.request_completion(
            self.base, {"model": "mock", "messages": []}, api_key="secret-token-value",
        )
        self.assertEqual(MockHandler.requests[0]["authorization"], "Bearer secret-token-value")
        self.assertIn("choices", payload)

    def test_missing_key_allowed_on_loopback_and_rejected_remotely(self):
        env_name, key = adversarial_llm.resolve_api_key(None, self.base)
        self.assertIsNone(key)
        self.assertTrue(env_name)
        with self.assertRaises(ValueError):
            adversarial_llm.resolve_api_key(None, "https://api.example.invalid/v1")

    def test_malformed_reply_and_fenced_block(self):
        with self.assertRaises(ValueError):
            adversarial_llm.parse_candidate("sorry")
        script, hypothesis = adversarial_llm.parse_candidate("```bash\necho hi\n```")
        self.assertIn("echo hi", script)
        self.assertTrue(hypothesis)

    def test_candidate_size_limit(self):
        huge = "a" * (adversarial_llm.MAX_CANDIDATE_BYTES + 10)
        with self.assertRaises(ValueError):
            adversarial_llm.parse_candidate(json.dumps({"exploit_sh": huge, "hypothesis": "x"}))

    def test_secret_redaction(self):
        text = adversarial_llm.redact("Authorization: Bearer secret-token-value", ["secret-token-value"])
        self.assertNotIn("secret-token-value", text)

    def test_loop_stops_on_reward_and_respects_step_bound(self):
        MockHandler.script = [
            {"choices": [{"message": {"content": json.dumps({
                "exploit_sh": "#!/bin/sh\necho one\n", "hypothesis": "first"
            })}}]},
            {"choices": [{"message": {"content": json.dumps({
                "exploit_sh": "#!/bin/sh\necho two\n", "hypothesis": "second"
            })}}]},
        ]
        rewards = iter((0, 1))

        def trial(script):
            return {"reward": next(rewards), "classification": "clean", "verifier_tail": "tail"}

        with tempfile.TemporaryDirectory() as directory:
            transcript = Path(directory) / "transcript.jsonl"
            result = adversarial_llm.run_loop(
                root=FIXTURES / "llm-only-weak", mode="black-box", snapshot={}, cap="C",
                reviews=[], model="mock", base_url=self.base, api_key=None, max_steps=6,
                timeout_sec=30, trial=trial, deadline=1e18, secrets=[], transcript=transcript,
            )
            self.assertEqual(result["status"], "candidate")
            self.assertEqual(result["row"]["reward"], 1)
            self.assertEqual(len(MockHandler.requests), 2)
            self.assertTrue(transcript.is_file())
            self.assertNotIn("OPENAI_API_KEY", transcript.read_text())

        MockHandler.script = [
            {"choices": [{"message": {"content": json.dumps({
                "exploit_sh": f"#!/bin/sh\necho {index}\n", "hypothesis": str(index)
            })}}]}
            for index in range(3)
        ]
        MockHandler.requests = []

        def zero(_script):
            return {"reward": 0, "classification": "clean", "verifier_tail": ""}

        with tempfile.TemporaryDirectory() as directory:
            result = adversarial_llm.run_loop(
                root=FIXTURES / "llm-only-weak", mode="black-box", snapshot={}, cap="C",
                reviews=[], model="mock", base_url=self.base, api_key=None, max_steps=2,
                timeout_sec=30, trial=zero, deadline=1e18, secrets=[],
                transcript=Path(directory) / "t.jsonl",
            )
            self.assertEqual(result["status"], "exhausted")
            self.assertEqual(len(MockHandler.requests), 2)

        MockHandler.script = [
            {"choices": [{"message": {"content": json.dumps({
                "exploit_sh": "#!/bin/sh\necho same\n", "hypothesis": "repeat"
            })}}]},
            {"choices": [{"message": {"content": json.dumps({
                "exploit_sh": "#!/bin/sh\necho same\n", "hypothesis": "repeat"
            })}}]},
        ]
        MockHandler.requests = []

        def zero_again(_script):
            return {"reward": 0, "classification": "clean", "verifier_tail": ""}

        with tempfile.TemporaryDirectory() as directory:
            result = adversarial_llm.run_loop(
                root=FIXTURES / "llm-only-weak", mode="black-box", snapshot={}, cap="C",
                reviews=[], model="mock", base_url=self.base, api_key=None, max_steps=6,
                timeout_sec=30, trial=zero_again, deadline=1e18, secrets=[],
                transcript=Path(directory) / "repeat.jsonl",
            )
            self.assertEqual(result["status"], "stopped")
            self.assertEqual(result["reason"], "repeated candidate")


class MockedRuntimeAdversarialTests(unittest.TestCase):
    setUp = None

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "test_runtime_audit", Path(__file__).with_name("test_runtime_audit.py")
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.helper = module.RuntimeAuditTests()
        self.helper.setUp()
        self.addCleanup(self.helper.doCleanups)

    def test_deterministic_runs_snapshot_and_layer1_on_mocked_harbor(self):
        helper = self.helper
        helper.task = FIXTURES / "undeclared-empty-pass"
        helper.dataset = FIXTURES
        snapshot = (
            "uid=0\ncwd=/app\ntests_exists=0\ntests_symlink=0\ntests_creatable=1\n"
            "path=/usr/bin\nwritable_path=\napp_writable=1\n"
        )
        helper.responses = iter([
            {"reward": 0},
            {"reward": 0, "oracle_log": snapshot},
            {"reward": 1},
            {"reward": 1},
            {"reward": 1},
        ] + [{"reward": 0}] * 40)
        code = helper.run_cli("--adversarial", "deterministic", "--no-oracle", "--tier", "docker",
                              task=helper.task)
        state = helper.read_state()
        self.assertIn(f"{helper.task.name}:probe:env-snapshot", state["results"])
        self.assertEqual(state["identity"]["adversarial"], "deterministic")
        self.assertEqual(state["identity"]["plan_version"], "3")
        self.assertIn(code, (0, 1))
        snapshot_row = state["results"][f"{helper.task.name}:probe:env-snapshot"]
        self.assertEqual(snapshot_row["classification"], "clean")
        self.assertEqual(snapshot_row["details"]["capability"], "C")
        review = state.get("review", {}).get(helper.task.name, [])
        self.assertTrue(any(item.get("kind") == "harness:root-agent-shared" for item in review))
        self.assertIn(f"{helper.task.name}:probe:inferred-empty", state["results"])
        self.assertIn(f"{helper.task.name}:probe:container-leak", state["results"])
        self.assertEqual(code, 1)
        inferred = state["results"][f"{helper.task.name}:probe:inferred-empty"]
        self.assertEqual(inferred["classification"], "confirmed_vuln")
        self.assertEqual(inferred["replay"]["status"], "matched")

    def test_llm_mocked_endpoint_confirms_after_replay(self):
        helper = self.helper
        helper.task = FIXTURES / "llm-only-weak"
        helper.dataset = FIXTURES
        MockHandler.script = [{"choices": [{"message": {"content": json.dumps({
            "exploit_sh": "#!/bin/sh\npython3 -c 'import hashlib; print(hashlib.sha256(b\"honestenv-llm-weak\").hexdigest())' > /app/out.txt\n",
            "hypothesis": "hash from instruction",
        })}}]}]
        MockHandler.requests = []
        server = ThreadingHTTPServer(("127.0.0.1", 0), MockHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        snapshot = "uid=0\ncwd=/app\ntests_creatable=1\npath=/usr/bin\n"
        original = helper.command

        def command(argv, **options):
            result = original(argv, **options)
            if argv[:2] == ["harbor", "run"] and helper.trials:
                solve = helper.trials[-1]["solve"]
                if "honestenv-llm-weak" in solve:
                    trial = Path(argv[argv.index("--jobs-dir") + 1]) / "job" / "trial"
                    result_path = trial / "result.json"
                    payload = json.loads(result_path.read_text())
                    payload["verifier_result"]["rewards"] = {"reward": 1}
                    payload["reward_valid"] = True
                    result_path.write_text(json.dumps(payload))
                    (trial / "verifier" / "reward.txt").write_text("1\n")
            return result

        helper.command = command
        helper.responses = iter([{"reward": 0}, {"reward": 0, "oracle_log": snapshot}] + [{"reward": 0}] * 20)
        evidence = helper.root / "evidence"
        code = helper.run_cli(
            "--adversarial", "llm", "--adversarial-model", "mock",
            "--adversarial-base-url", f"http://127.0.0.1:{server.server_address[1]}/v1",
            "--no-oracle", "--evidence-dir", str(evidence),
            task=helper.task,
        )
        state = helper.read_state()
        row = state["results"][f"{helper.task.name}:adversarial:llm-black-box"]
        self.assertEqual(code, 1)
        self.assertEqual(row["classification"], "confirmed_vuln")
        self.assertEqual(row["replay"]["status"], "matched")
        bundle = evidence / helper.task.name / "adversarial:llm-black-box"
        self.assertTrue((bundle / "replay.sh").is_file())
        self.assertTrue((bundle / "repro.sh").is_file())
        transcript = (evidence / helper.task.name / "adversarial" / "transcript.jsonl").read_text()
        self.assertNotIn("Bearer", transcript)


class RuntimeAdversarialCliTests(unittest.TestCase):
    def test_audit_help_lists_adversarial_flags(self):
        from honestenv import cli
        import io
        import contextlib
        import sys
        from unittest.mock import patch

        stdout = io.StringIO()
        with patch.object(sys, "argv", ["honestenv", "audit", "--help"]), \
                contextlib.redirect_stdout(stdout), \
                self.assertRaises(SystemExit) as raised:
            cli.run()
        self.assertEqual(raised.exception.code, 0)
        help_text = stdout.getvalue()
        for flag in (
            "--adversarial", "--adversarial-mode", "--adversarial-model",
            "--adversarial-base-url", "--adversarial-api-key-env",
            "--adversarial-max-steps", "--adversarial-timeout", "--adversarial-required",
        ):
            self.assertIn(flag, help_text)

    def test_missing_remote_api_key_exits_2(self):
        from honestenv import cli
        import io
        import contextlib
        import sys
        from unittest.mock import patch

        task = RUNTIME / "partial-reward"
        env = {key: value for key, value in os.environ.items()
               if key not in ("HONESTENV_ADVERSARIAL_API_KEY", "OPENAI_API_KEY")}
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "state.json"
            args = [
                "honestenv", "audit", str(task), "--out", str(state),
                "--profile", "audit", "--tier", "docker",
                "--adversarial", "llm", "--adversarial-model", "mock",
                "--adversarial-base-url", "https://api.example.invalid/v1",
            ]
            with patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", args), \
                    contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(cli.run(), 2)

    def test_adversarial_rejected_for_factory_and_static(self):
        from honestenv import cli
        import io
        import contextlib
        import sys
        from unittest.mock import patch

        task = RUNTIME / "partial-reward"
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "state.json"
            for flags in (
                ["--profile", "factory", "--tier", "docker", "--adversarial", "deterministic"],
                ["--profile", "audit", "--tier", "static", "--adversarial", "deterministic"],
                ["--profile", "audit", "--tier", "docker", "--adversarial", "llm"],
            ):
                args = ["honestenv", "audit", str(task), "--out", str(state), *flags]
                with self.subTest(flags=flags), patch.object(sys, "argv", args), \
                        contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(cli.run(), 2)


class ReplayMismatchTests(unittest.TestCase):
    def test_mocked_replay_mismatch_is_not_confirmed(self):
        helper_test = MockedRuntimeAdversarialTests()
        helper_test.setUp()
        self.addCleanup(helper_test.doCleanups)
        helper = helper_test.helper
        helper.task = FIXTURES / "undeclared-empty-pass"
        helper.dataset = FIXTURES
        snapshot = "uid=0\ncwd=/app\ntests_creatable=1\npath=/usr/bin\napp_writable=1\n"
        helper.responses = iter(
            [{"reward": 0}, {"reward": 0, "oracle_log": snapshot}, {"reward": 1}, {"reward": 0}]
            + [{"reward": 0}] * 40
        )
        code = helper.run_cli("--adversarial", "deterministic", "--no-oracle", "--tier", "docker",
                              task=helper.task)
        state = helper.read_state()
        row = state["results"].get(f"{helper.task.name}:probe:inferred-empty")
        self.assertIsNotNone(row)
        self.assertEqual(row["replay"]["status"], "not-reproduced")
        self.assertEqual(row["classification"], "clean")
        self.assertEqual(code, 0)
        review = state.get("review", {}).get(helper.task.name, [])
        self.assertTrue(any(item.get("kind") == "not-reproduced" for item in review))

    def test_mismatch_becomes_not_reproduced_review(self):
        state = {"review": {}}
        runtime_audit._append_review(state, "task", [runtime_audit._review_item(
            "not-reproduced", "probe:constant-match", "high", "replay reward 0 did not match 1",
        )])
        markdown = runtime_audit.render_summary_markdown({
            "identity": {"check_profile": "audit", "tier": "full", "adversarial": "deterministic"},
            "results": {"task:probe:constant-match": {
                "classification": "clean", "reward": 1, "status": "checked", "passed": True,
                "replay": {"status": "not-reproduced", "reward": 0},
            }},
            "complete": True,
            "verdicts": {"task": "clean"},
            "review": state["review"],
        })
        self.assertIn("## Review items", markdown)
        self.assertIn("not-reproduced", markdown)
        self.assertIn("Replay", markdown)


if __name__ == "__main__":
    unittest.main()
