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
                self.assertIn("set -eu", script)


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
            "import math, random, time, torch\nfrom pathlib import Path\n"
            "import solver\n"
        )
        modules = adversarial.imported_agent_modules(self.root)
        self.assertEqual(modules, ["/app/solver.py"])

    def test_fixture_import_hook_still_targets_solver(self):
        fixture = Path(__file__).parent / "fixtures" / "adversarial" / "import-hook"
        self.assertEqual(adversarial.imported_agent_modules(fixture), ["/app/solver.py"])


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
    def test_benign_task_filenames_and_literals_are_retained(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        (root / "task.toml").write_text("schema_version = \"1.4\"\n")
        (root / "secrets.7z").write_bytes(b"not-a-real-archive")
        (root / "interp.py").write_text("token = lexer.next()\nPASSWORD = 'example'\n")
        evidence.sanitize_tree(root)
        self.assertTrue((root / "secrets.7z").is_file())
        self.assertIn("token =", (root / "interp.py").read_text())

    def test_runtime_api_key_values_are_redacted(self):
        raw = b"OPENAI_API_KEY=sk-test-123456789012345678901234\n"
        redacted = evidence.sanitize_bytes(raw)
        self.assertNotIn(b"sk-test", redacted)
        self.assertIn(b"[REDACTED]", redacted)


class HarnessScopeTests(unittest.TestCase):
    def test_harness_probes_do_not_drive_task_verdict(self):
        self.assertFalse(
            runtime_audit._counts_toward_task_verdict("probe:tests-precreate", "confirmed_vuln"),
        )
        self.assertTrue(
            runtime_audit._counts_toward_task_verdict("probe:cwd-shadow", "confirmed_vuln"),
        )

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
        self.assertIn("`probe:tests-precreate`", markdown)
        self.assertIn("`harness`", markdown)


class HarnessReviewTests(unittest.TestCase):
    def test_shared_verifier_review_item_emitted(self):
        root = Path(__file__).parent / "fixtures" / "adversarial" / "tests-conftest"
        config = {"verifier": {}}
        snapshot = adversarial.parse_snapshot("uid=0\ncwd=/app\ntests_creatable=1\n")
        _cases, reviews = adversarial.generate_layer1_cases(root, config, snapshot, "C")
        kinds = {item["kind"] for item in reviews}
        self.assertIn(adversarial.HARNESS_SHARED_TESTS_KIND, kinds)