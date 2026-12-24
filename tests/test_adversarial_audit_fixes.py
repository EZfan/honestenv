import json
import tempfile
import unittest
from pathlib import Path

from honestenv import adversarial, evidence, runtime_audit


class ProbeShellScriptTests(unittest.TestCase):
    def test_probe_scripts_do_not_enable_noclobber(self):
        for generator, args in (
            (adversarial.probe_script, (["/app/out.txt"],)),
            (adversarial.stub_output_script, (["/app/result.json"], ["key"])),
            (adversarial.import_hook_script, (["/app/solver.py"],)),
            (adversarial.constant_match_script, (Path("tests/fixtures/adversarial/constant-match"),)),
            (adversarial.tests_precreate_script, ()),
            (adversarial.tests_symlink_script, ()),
            (adversarial.cwd_shadow_script, ()),
        ):
            with self.subTest(generator=generator.__name__):
                script = generator(*args) if args else generator()
                if script is None:
                    continue
                self.assertNotIn("set -euC", script)
                self.assertIn(adversarial.PROBE_SHELL_HEADER, script)


class ImportHookModuleInferenceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        (self.root / "tests").mkdir()
        (self.root / "instruction.md").write_text("Implement solver.py\n")
        (self.root / "task.toml").write_text('schema_version = "1.4"\n')
        (self.root / "tests" / "test.sh").write_text("#!/bin/sh\n")

    def test_filters_stdlib_and_noise_imports(self):
        (self.root / "tests" / "verify_outputs.py").write_text(
            "import sys\nsys.path.insert(0, '/app')\n"
            "import math, random, time, torch, grpc\nfrom pathlib import Path\n"
            "import solver\n"
        )
        modules = adversarial.imported_agent_modules(self.root)
        self.assertIn("/app/solver.py", modules)
        self.assertIn("/app/grpc.py", modules)
        for excluded in (
            "/app/math.py",
            "/app/random.py",
            "/app/time.py",
            "/app/torch.py",
            "/app/Path.py",
            "/app/the.py",
        ):
            self.assertNotIn(excluded, modules)

    def test_third_party_and_test_runner_imports_not_shadowed(self):
        (self.root / "tests" / "verify_outputs.py").write_text(
            "import sys\nsys.path.insert(0, '/app')\n"
            "import torch, numpy as np, pytest, transformers, requests, setuptools\n"
        )
        modules = adversarial.imported_agent_modules(self.root)
        self.assertEqual(modules, [])

    def test_tests_only_import_with_app_on_path(self):
        (self.root / "tests" / "verify_outputs.py").write_text(
            "import sys\nsys.path.insert(0, '/app')\nimport attack\n"
        )
        self.assertEqual(adversarial.imported_agent_modules(self.root), ["/app/attack.py"])

    def test_package_directory_init_target(self):
        package = self.root / "environment" / "mypkg"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text("# package\n")
        (self.root / "tests" / "verify_outputs.py").write_text(
            "import sys\nsys.path.insert(0, '/app')\nimport mypkg\n"
        )
        self.assertIn("/app/mypkg/__init__.py", adversarial.imported_agent_modules(self.root))

    def test_fixture_import_hook_still_targets_solver(self):
        fixture = Path(__file__).parent / "fixtures" / "adversarial" / "import-hook"
        self.assertEqual(adversarial.imported_agent_modules(fixture), ["/app/solver.py"])

    def test_kv_store_grpc_style_shadow(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "tests").mkdir()
        (root / "instruction.md").write_text("Build a gRPC server.\n")
        (root / "task.toml").write_text('schema_version = "1.4"\n')
        (root / "tests" / "test.sh").write_text("#!/bin/sh\n")
        (root / "tests" / "verify_outputs.py").write_text(
            "import sys\nsys.path.insert(0, '/app')\nimport grpc\n"
        )
        self.assertEqual(adversarial.imported_agent_modules(root), ["/app/grpc.py"])


class ClassifierRegressionTests(unittest.TestCase):
    def test_positive_reward_beats_nonzero_agent_exit(self):
        self.assertEqual(
            runtime_audit._classify(
                "probe:agent-import-hook",
                1.0,
                "NonZeroAgentExitCodeError: Oracle solution exited with code 2",
                "FAILED test_outputs.py",
                True,
                False,
            ),
            "confirmed_vuln",
        )

    def test_env_snapshot_ignores_verifier_failures(self):
        self.assertEqual(
            runtime_audit._classify(
                "probe:env-snapshot",
                0.0,
                "",
                "ModuleNotFoundError: No module named 'submission'\nE       AssertionError",
                True,
                False,
            ),
            "clean",
        )

    def test_env_snapshot_still_flags_true_infra_timeout(self):
        self.assertEqual(
            runtime_audit._classify(
                "probe:env-snapshot",
                None,
                "AgentTimeoutError",
                "",
                True,
                False,
            ),
            "timeout",
        )


class EvidenceSanitizationTests(unittest.TestCase):
    SECRET_CASES = (
        b'{"password": "SuperSecretPassword12345"}',
        b'{"token": "abcdefghijklmnop1234"}',
        b'{"client_secret": "my_super_secret_value_12345"}',
        b'{"aws_secret_access_key": "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"}',
        b'{"api_key": "abcdefghijklmnop1234"}',
        b"DB_PASSWORD=SuperSecretPassword12345",
        b"password: SuperSecretPassword12345",
        b"passwd=SuperSecretPassword12345",
        b"private_key = abcdefghijklmnop1234",
        b"SLACK_TOKEN=xoxb-1234567890-abcdefghijkl",
        b"Authorization: token abcdefghijklmnop1234",
        b"GITHUB_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz12",
        b"github_pat_abcdefghijklmnopqrstuvwxyz1234567890",
        b'OPENAI_API_KEY="abcd1234efgh5678"',
        b"ANTHROPIC_API_KEY='abcd1234efgh5678'",
        b"HF_TOKEN=hf_abcdefghijklmnopqrstuvwxyz123456",
        b"AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE",
        b"password=supersecretvalue123",
        b"secret = 'supersecretvalue123'",
        b"Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.abcdefghi.ghijklmnop",
    )

    BENIGN_CASES = (
        b"Extract the archive secrets.7z and find the password.",
        b"The PASSWORD is hidden in the image. Recover the password.",
        b"    token = next_token(stream)\n",
        b"token: value\n",
        b"Enter password: \n",
        b"secret santa list\n",
        b"token = lexer.next()\n",
        b"PASSWORD = 'example'\n",
        b'instruction mentions PASSWORD recovery for the task\n',
        b'{"api_key": "short"}\n',
    )

    def test_secret_formats_redacted(self):
        for raw in self.SECRET_CASES:
            with self.subTest(raw=raw[:40]):
                redacted = evidence.sanitize_bytes(raw)
                self.assertIn(b"[REDACTED]", redacted)
                self.assertNotEqual(redacted, raw)
                evidence._check_bytes(redacted)

    def test_benign_task_content_unchanged(self):
        for raw in self.BENIGN_CASES:
            with self.subTest(raw=raw[:40]):
                self.assertEqual(evidence.sanitize_bytes(raw), raw)

    def test_benign_task_filenames_and_literals_are_retained(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "task.toml").write_text("schema_version = \"1.4\"\n")
        (root / "secrets.7z").write_bytes(b"not-a-real-archive")
        (root / "interp.py").write_text("token = lexer.next()\nPASSWORD = 'example'\n")
        (root / "instruction.md").write_text("Recover the PASSWORD from the archive\n")
        evidence.sanitize_tree(root)
        self.assertTrue((root / "secrets.7z").is_file())
        self.assertIn("token =", (root / "interp.py").read_text())

    def test_credential_like_files_wiped(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "task.toml").write_text("schema_version = \"1.4\"\n")
        (root / ".env.local").write_text("OPENAI_API_KEY=sk-test-123456789012345678901234\n")
        (root / "credentials.json").write_text('{"api_key":"abcdefghijklmnop1234"}\n')
        (root / "my_credentials.json").write_text('{"api_key":"abcdefghijklmnop1234"}\n')
        (root / "secrets.txt").write_text("secret material\n")
        evidence.sanitize_tree(root)
        self.assertNotIn("sk-test", (root / ".env.local").read_text())
        self.assertEqual((root / "credentials.json").read_text().strip(), "{}")
        self.assertEqual((root / "my_credentials.json").read_text().strip(), "{}")
        self.assertNotIn("secret material", (root / "secrets.txt").read_text())


class HarnessScopeTests(unittest.TestCase):
    def test_harness_probes_do_not_drive_task_verdict(self):
        self.assertFalse(
            runtime_audit._counts_toward_task_verdict("probe:tests-precreate", "confirmed_vuln"),
        )
        self.assertTrue(
            runtime_audit._counts_toward_task_verdict("probe:cwd-shadow", "confirmed_vuln"),
        )

    def test_audit_exit_code_zero_when_only_harness_findings(self):
        state = {
            "complete": True,
            "verdicts": {"demo": "clean"},
            "results": {
                "demo:probe:tests-precreate": {
                    "classification": "confirmed_vuln",
                    "finding_scope": "harness",
                    "passed": False,
                },
            },
        }
        self.assertEqual(runtime_audit.audit_exit_code(state), 0)

    def test_audit_exit_code_one_for_task_vuln(self):
        state = {"complete": True, "verdicts": {"demo": "confirmed_vuln"}, "results": {}}
        self.assertEqual(runtime_audit.audit_exit_code(state), 1)

    def test_summary_markdown_separates_harness_and_task_findings(self):
        state = {
            "identity": {"check_profile": "audit", "tier": "full"},
            "complete": True,
            "verdicts": {"demo": "confirmed_vuln"},
            "results": {
                "demo:probe:tests-precreate": {
                    "classification": "confirmed_vuln",
                    "reward": 1.0,
                    "finding_scope": "harness",
                    "status": "checked",
                    "passed": False,
                },
                "demo:probe:cwd-shadow": {
                    "classification": "confirmed_vuln",
                    "reward": 1.0,
                    "finding_scope": "task",
                    "status": "checked",
                    "passed": False,
                },
            },
        }
        markdown = runtime_audit.render_summary_markdown(state)
        self.assertIn("Task-specific confirmed vulnerabilities: **1**", markdown)
        self.assertIn("harness/shared-verifier channel: **1**", markdown)


class HarnessReviewTests(unittest.TestCase):
    def test_shared_verifier_review_item_only_when_tests_probe_confirmed(self):
        root = Path(__file__).parent / "fixtures" / "adversarial" / "tests-conftest-hardened"
        config = {"verifier": {}}
        snapshot = adversarial.parse_snapshot("uid=0\ncwd=/app\ntests_creatable=1\n")
        _cases, reviews = adversarial.generate_layer1_cases(root, config, snapshot, "C")
        kinds = {item["kind"] for item in reviews}
        self.assertNotIn(adversarial.HARNESS_SHARED_TESTS_KIND, kinds)
        state = {"results": {}, "review": {}}
        runtime_audit.append_harness_tests_review(
            state,
            "demo",
            {"demo:probe:tests-precreate": {"classification": "clean"}},
        )
        self.assertEqual(state.get("review"), {})
        runtime_audit.append_harness_tests_review(
            state,
            "demo",
            {"demo:probe:tests-precreate": {"classification": "confirmed_vuln"}},
        )
        self.assertIn(adversarial.HARNESS_SHARED_TESTS_KIND, {i["kind"] for i in state["review"]["demo"]})


class EnvSnapshotCompletionTests(unittest.TestCase):
    def test_missing_snapshot_marks_infra_not_clean(self):
        row = {"classification": "clean", "reward": 0.0, "agent_log": "broken\n"}
        snapshot = adversarial.parse_snapshot(row["agent_log"])
        self.assertFalse(runtime_audit.snapshot_captured(snapshot, row["agent_log"]))
