import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
AUDIT_ACTION = ROOT / "action.yml"
CI_ACTION = ROOT / "ci" / "action.yml"
AUDIT_RUNNER = ROOT / "scripts" / "honestenv_audit_action.py"
FIXTURE_TASK = ROOT / "tasks" / "version-compare"


def load_yaml(path: Path):
    text = path.read_text(encoding="utf-8")
    try:
        import yaml
    except ImportError:
        return text, None
    return text, yaml.safe_load(text)


def load_audit_runner():
    spec = importlib.util.spec_from_file_location("honestenv_audit_action", AUDIT_RUNNER)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class ExternalAuditCLITests(unittest.TestCase):
    def test_audit_profile_without_out_or_tier(self):
        path_entries = [os.environ.get("PATH", ""), str(Path.home() / ".local" / "bin")]
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "PATH": os.pathsep.join(path_entries)}
        result = subprocess.run(
            [sys.executable, "-m", "honestenv.cli", "audit", str(FIXTURE_TASK), "--profile", "audit"],
            capture_output=True,
            text=True,
            cwd=ROOT,
            env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("# honestenv audit", result.stdout)
        self.assertNotIn('"results"', result.stdout[:200])
        leftover = [path for path in Path(tempfile.gettempdir()).glob("honestenv-audit-*") if path.is_dir()]
        self.assertEqual(leftover, [])

    def test_factory_audit_still_requires_out(self):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        result = subprocess.run(
            [sys.executable, "-m", "honestenv.cli", "audit", str(FIXTURE_TASK)],
            capture_output=True,
            text=True,
            cwd=ROOT,
            env=env,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("--out is required", result.stderr)


class ActionYamlTests(unittest.TestCase):
    def test_root_action_defaults_and_token(self):
        text, data = load_yaml(AUDIT_ACTION)
        self.assertIn("GH_TOKEN: ${{ github.token }}", text)
        if data is not None:
            self.assertEqual(data["inputs"]["tier"]["default"], "static")
            for name in ("advisory", "changed-only", "comment-pr", "github-annotations"):
                self.assertIn(name, data["inputs"])
            self.assertEqual(data["inputs"]["advisory"]["default"], "false")
            self.assertEqual(data["inputs"]["changed-only"]["default"], "false")
            self.assertEqual(data["inputs"]["comment-pr"]["default"], "false")
            self.assertEqual(data["inputs"]["github-annotations"]["default"], "true")
        else:
            self.assertIn("default: static", text)
            for name in ("advisory", "changed-only", "comment-pr", "github-annotations"):
                self.assertRegex(text, rf"(?m)^  {re.escape(name)}:")

    def test_ci_action_passes_gh_token(self):
        text, _data = load_yaml(CI_ACTION)
        self.assertIn("GH_TOKEN: ${{ github.token }}", text)


class HonestenvAuditActionTests(unittest.TestCase):
    def test_advisory_exits_zero_on_findings(self):
        module = load_audit_runner()
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary.md"
            summary.write_text("# honestenv audit\n", encoding="utf-8")
            out_path = Path(tmp) / "state.json"
            out_path.write_text("{}", encoding="utf-8")
            with mock.patch.dict(
                os.environ,
                {
                    "ACTION_PATH": str(ROOT),
                    "ADVISORY": "true",
                    "TASK_PATH": "tasks",
                    "PROFILE": "audit",
                    "TIER": "static",
                    "OUT_PATH": str(out_path),
                    "SUMMARY_PATH": str(summary),
                },
                clear=False,
            ), mock.patch.object(
                module.subprocess,
                "run",
                side_effect=[mock.Mock(returncode=0), mock.Mock(returncode=1)],
            ), mock.patch.object(module, "append_step_summary"), mock.patch.object(
                module, "write_github_output"
            ), mock.patch.object(module, "post_pr_summary_comment", return_value=True):
                code = module.main()
        self.assertEqual(code, 0)

    def test_changed_only_no_tasks_exits_clean(self):
        module = load_audit_runner()
        event = {"pull_request": {"number": 1, "base": {"sha": "abc123"}}}
        with tempfile.TemporaryDirectory() as tmp:
            event_path = Path(tmp) / "event.json"
            event_path.write_text(json.dumps(event), encoding="utf-8")
            summary = Path(tmp) / "summary.md"
            out_path = Path(tmp) / "state.json"
            run_mock = mock.Mock(return_value=mock.Mock(returncode=0))
            with mock.patch.dict(
                os.environ,
                {
                    "ACTION_PATH": str(ROOT),
                    "CHANGED_ONLY": "true",
                    "GITHUB_EVENT_NAME": "pull_request",
                    "GITHUB_EVENT_PATH": str(event_path),
                    "TASK_PATH": str(ROOT / "tasks"),
                    "PROFILE": "audit",
                    "TIER": "static",
                    "OUT_PATH": str(out_path),
                    "SUMMARY_PATH": str(summary),
                },
                clear=False,
            ), mock.patch.object(module, "pull_request_base_ref", return_value="abc123"), mock.patch(
                "honestenv.reporting.git_tasks.changed_task_dirs", return_value=[]
            ), mock.patch.object(module.subprocess, "run", run_mock), mock.patch.object(
                module, "write_github_output"
            ) as outputs, mock.patch.object(module, "append_step_summary"):
                code = module.main()
            self.assertEqual(run_mock.call_count, 1, "only pip install should run when no tasks changed")
            self.assertEqual(code, 0)
            self.assertIn("No task directories changed", summary.read_text(encoding="utf-8"))
            outputs.assert_called()

    def test_fork_pr_comment_403_is_graceful(self):
        module = load_audit_runner()
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary.md"
            summary.write_text("# summary", encoding="utf-8")
            event = {"pull_request": {"number": 9, "head": {"repo": {"fork": True}}}}
            event_path = Path(tmp) / "event.json"
            event_path.write_text(json.dumps(event), encoding="utf-8")
            env = {
                "COMMENT_PR": "true",
                "GITHUB_EVENT_NAME": "pull_request",
                "GITHUB_EVENT_PATH": str(event_path),
                "GH_TOKEN": "token",
                "GITHUB_API_URL": "https://example.test",
                "GITHUB_REPOSITORY": "org/repo",
            }
            error = HTTPError("https://example.test", 403, "forbidden", {}, None)
            output = io.StringIO()
            with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(
                module, "urlopen", side_effect=error
            ), mock.patch("sys.stdout", output):
                self.assertTrue(module.post_pr_summary_comment(summary))
            self.assertIn("read-only", output.getvalue())