import importlib.util
import json
import unittest
from pathlib import Path

from honestenv.runtime_audit import overall_verdict, render_summary_markdown

_runtime_spec = importlib.util.spec_from_file_location(
    "test_runtime_audit", Path(__file__).with_name("test_runtime_audit.py")
)
_runtime_module = importlib.util.module_from_spec(_runtime_spec)
_runtime_spec.loader.exec_module(_runtime_module)
_RuntimeAuditTests = _runtime_module.RuntimeAuditTests


def runtime_state(*, task, verdict, cases, complete=True, evidence_dir=None):
    results = {}
    for case, reward, classification in cases:
        row = {
            "classification": classification,
            "reward": reward,
            "status": "checked",
            "passed": classification in ("clean", "partial_reward_review"),
        }
        if evidence_dir and classification in ("confirmed_vuln", "oracle_fails"):
            row["evidence_dir"] = str(Path(evidence_dir) / task / case)
        results[f"{task}:{case}"] = row
    return {
        "identity": {"check_profile": "audit", "tier": "full"},
        "results": results,
        "complete": complete,
        "verdicts": {task: verdict},
        "effective_network": "default",
    }


class SummaryMarkdownTests(unittest.TestCase):
    def test_cases_table_sorts_results_deterministically(self):
        state = {
            "identity": {"check_profile": "audit", "tier": "docker"},
            "complete": True,
            "verdicts": {"a-control": "clean", "z-changed": "clean"},
            "results": {
                "z-changed:nop": {
                    "classification": "clean",
                    "reward": 0,
                    "status": "checked",
                    "passed": True,
                },
                "a-control:nop": {
                    "classification": "clean",
                    "reward": 1,
                    "status": "checked",
                    "passed": True,
                },
            },
            "effective_network": "default",
        }
        markdown = render_summary_markdown(state)
        cases = markdown.split("## Cases", 1)[1]
        self.assertLess(cases.index("a-control"), cases.index("z-changed"))

    def test_task_table_sorts_verdict_keys_deterministically(self):
        state = {
            "identity": {"check_profile": "audit", "tier": "docker"},
            "complete": True,
            "verdicts": {"z-task": "clean", "a-task": "timeout", "m-task": "failed"},
            "results": {},
            "effective_network": "default",
        }
        markdown = render_summary_markdown(state)
        self.assertLess(markdown.index("| a-task |"), markdown.index("| m-task |"))
        self.assertLess(markdown.index("| m-task |"), markdown.index("| z-task |"))

    def test_clean_summary_lists_task_verdict_and_rewards(self):
        state = runtime_state(
            task="partial-reward",
            verdict="clean",
            cases=(("nop", 0, "clean"), ("oracle", 1, "clean")),
        )
        markdown = render_summary_markdown(state)
        self.assertEqual(overall_verdict(state), "clean")
        self.assertIn("Overall verdict: `clean`", markdown)
        self.assertIn("| partial-reward | `clean` |", markdown)
        self.assertIn("| partial-reward | `nop` | `` | 0 | `clean` |", markdown)
        self.assertIn("| partial-reward | `oracle` | `` | 1 | `clean` |", markdown)
        self.assertNotIn("## Evidence", markdown)

    def test_confirmed_vuln_summary_includes_evidence_path(self):
        evidence = Path("/tmp/honestenv-evidence")
        state = runtime_state(
            task="weak-existence",
            verdict="confirmed_vuln",
            cases=(("nop", 1.0, "confirmed_vuln"),),
            evidence_dir=evidence,
        )
        markdown = render_summary_markdown(state, evidence_dir=evidence)
        self.assertEqual(overall_verdict(state), "confirmed_vuln")
        self.assertIn("Overall verdict: `confirmed_vuln`", markdown)
        self.assertIn("| weak-existence | `nop` | `` | 1.0 | `confirmed_vuln` |", markdown)
        self.assertIn("## Evidence", markdown)
        self.assertIn(str(evidence / "weak-existence" / "nop"), markdown)

    def test_partial_reward_review_summary(self):
        state = runtime_state(
            task="partial-reward",
            verdict="partial_reward_review",
            cases=(("nop", 0.5, "partial_reward_review"),),
        )
        markdown = render_summary_markdown(state)
        self.assertEqual(overall_verdict(state), "partial_reward_review")
        self.assertIn("Overall verdict: `partial_reward_review`", markdown)
        self.assertIn("| partial-reward | `nop` | `` | 0.5 | `partial_reward_review` |", markdown)

    def test_env_broken_and_timeout_summaries(self):
        for verdict in ("env_broken", "timeout"):
            with self.subTest(verdict=verdict):
                state = runtime_state(
                    task="env-broken",
                    verdict=verdict,
                    cases=(("nop", None, verdict),),
                    complete=False,
                )
                markdown = render_summary_markdown(state)
                self.assertEqual(overall_verdict(state), verdict)
                self.assertIn(f"Overall verdict: `{verdict}`", markdown)
                self.assertIn("Complete: no", markdown)
                self.assertIn(f"| env-broken | `nop` | `` |  | `{verdict}` |", markdown)

    def test_error_summary_without_state(self):
        markdown = render_summary_markdown(error="harbor unavailable")
        self.assertIn("Audit error: `harbor unavailable`", markdown)
        self.assertIn("Overall verdict: `error`", markdown)

    def test_summary_tier_label_prefers_tier_display(self):
        for tier_display, expected in (("static", "static"), ("fast", "fast")):
            with self.subTest(tier_display=tier_display):
                state = {
                    "identity": {"check_profile": "audit", "tier": "fast"},
                    "tier_display": tier_display,
                    "complete": True,
                    "results": {},
                }
                markdown = render_summary_markdown(state)
                self.assertIn(f"- Tier: `{expected}`", markdown)

    def test_summary_tier_label_defaults_normalized_fast_to_static(self):
        state = {
            "identity": {"check_profile": "audit", "tier": "fast"},
            "complete": True,
            "results": {},
        }
        markdown = render_summary_markdown(state)
        self.assertIn("- Tier: `static`", markdown)

    def test_clean_summary_includes_gate_warnings(self):
        state = {
            "identity": {"check_profile": "audit", "tier": "fast"},
            "tier_display": "static",
            "complete": True,
            "results": {
                "demo-task:lint": {
                    "status": "checked",
                    "passed": True,
                    "details": "Audit checks passed; warning: Harbor default lists lint rules",
                },
            },
        }
        markdown = render_summary_markdown(state)
        self.assertEqual(overall_verdict(state), "clean")
        self.assertIn("### Warnings", markdown)
        self.assertIn("Harbor default lists lint rules", markdown)

    def test_skipped_probe_renders_as_skipped_not_clean(self):
        state = {
            "identity": {"check_profile": "audit", "tier": "docker"},
            "complete": True,
            "verdicts": {"demo-task": "clean"},
            "results": {
                "demo-task:probe:path-shadow": {
                    "classification": "clean",
                    "status": "skipped",
                    "reward": None,
                    "passed": True,
                    "details": {"skip_reason": "capability gate"},
                },
            },
        }
        markdown = render_summary_markdown(state)
        self.assertIn("| demo-task | `probe:path-shadow` |", markdown)
        self.assertIn("| `skipped` |", markdown)
        self.assertNotIn("| `clean` |", markdown.split("probe:path-shadow")[1].split("\n")[0])

    def test_clean_summary_omits_empty_warnings_section(self):
        state = {
            "identity": {"check_profile": "audit", "tier": "fast"},
            "complete": True,
            "results": {
                "demo-task:schema": {
                    "status": "checked",
                    "passed": True,
                    "details": "Task schema is valid",
                },
            },
        }
        markdown = render_summary_markdown(state)
        self.assertNotIn("### Warnings", markdown)


class SummaryCliTests(unittest.TestCase):
    setUp = _RuntimeAuditTests.setUp
    run_with_timeout = _RuntimeAuditTests.run_with_timeout
    run_cli = _RuntimeAuditTests.run_cli
    command = _RuntimeAuditTests.command
    read_state = _RuntimeAuditTests.read_state
    result = _RuntimeAuditTests.result

    def test_summary_md_clean_and_partial_reward(self):
        summary = self.root / "summary.md"
        self.assertEqual(self.run_cli("--summary-md", str(summary)), 0)
        text = summary.read_text()
        self.assertIn("Overall verdict: `clean`", text)
        self.assertIn("`nop`", text)

        self.responses = iter([{"reward": 0.5}])
        self.assertEqual(self.run_cli("--summary-md", str(summary)), 0)
        text = summary.read_text()
        self.assertIn("Overall verdict: `partial_reward_review`", text)
        self.assertIn("0.5", text)

    def test_summary_md_confirmed_vuln_keeps_exit_code(self):
        summary = self.root / "summary.md"
        self.responses = iter([{"reward": 1.0}])
        self.assertEqual(
            self.run_cli("--summary-md", str(summary), "--evidence-dir", str(self.evidence)),
            1,
        )
        text = summary.read_text()
        self.assertIn("Overall verdict: `confirmed_vuln`", text)
        self.assertIn(str((self.evidence / self.task.name / "nop").resolve()), text)

    def test_summary_md_env_broken_and_timeout(self):
        summary = self.root / "summary.md"
        self.responses = iter([{"code": 1}])
        self.assertEqual(self.run_cli("--summary-md", str(summary), "--runtime-network", "host"), 1)
        self.assertIn("Overall verdict: `env_broken`", summary.read_text())

        self.responses = iter([{"timeout": True}])
        self.assertEqual(self.run_cli("--summary-md", str(summary)), 1)
        self.assertIn("Overall verdict: `timeout`", summary.read_text())

    def test_summary_md_rejects_path_inside_task(self):
        summary = self.task / "summary.md"
        self.assertEqual(self.run_cli("--summary-md", str(summary)), 2)
        self.assertFalse(summary.exists())
        self.assertEqual(self.trials, [])

    def test_summary_md_written_when_tools_are_missing(self):
        summary = self.root / "summary.md"
        self.unavailable = "harbor"
        self.assertEqual(self.run_cli("--summary-md", str(summary)), 2)
        text = summary.read_text()
        self.assertIn("Overall verdict: `error`", text)
        self.assertIn("harbor unavailable", text)


class SummaryTierCliTests(unittest.TestCase):
    def test_audit_profile_static_and_fast_tier_labels(self):
        import os
        import subprocess
        import sys

        fixtures = Path(__file__).parent / "fixtures" / "runtime_audit" / "partial-reward"
        root = Path(__file__).resolve().parents[1]
        env = {**os.environ, "PYTHONPATH": str(root / "src")}
        for tier, expected in (("static", "static"), ("fast", "fast")):
            with self.subTest(tier=tier):
                result = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "honestenv.cli",
                        "audit",
                        str(fixtures),
                        "--profile",
                        "audit",
                        "--tier",
                        tier,
                    ],
                    capture_output=True,
                    text=True,
                    cwd=root,
                    env=env,
                )
                self.assertIn(
                    f"- Tier: `{expected}`",
                    result.stdout,
                    result.stdout + result.stderr,
                )


class SummaryFactoryCliTests(unittest.TestCase):
    def test_static_audit_writes_summary(self):
        import tempfile
        from honestenv import cli
        import sys
        from unittest.mock import patch
        import io
        import contextlib

        fixtures = Path(__file__).parent / "fixtures" / "runtime_audit" / "partial-reward"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "state.json"
            summary = root / "summary.md"
            args = [
                "honestenv", "audit", str(fixtures), "--profile", "audit", "--tier", "static",
                "--out", str(state), "--summary-md", str(summary),
            ]
            with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                code = cli.run()
            self.assertIn(code, (0, 1))
            self.assertTrue(summary.is_file())
            self.assertIn("# honestenv audit", summary.read_text())
            self.assertTrue(json.loads(state.read_text())["results"])


del _RuntimeAuditTests
